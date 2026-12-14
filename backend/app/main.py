import asyncio
import io
import json
import os
import pandas as pd
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel
from app.vi_cluster import base as vi_base
import logging
from app.core.logging_stream import QueueLogHandler
from app.core.config import USERS, ACCESS_TOKEN_EXPIRE_MINUTES, SECRET_KEY, ALGORITHM
from typing import Optional
import zipfile
import uuid
import time
from datetime import datetime, timedelta
from typing import Optional
from fastapi import Depends, FastAPI, HTTPException, status, Form
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
import jwt  # PyJWT import
from pydantic import BaseModel
import numpy as np
import re
import matplotlib.pyplot as plt

app = FastAPI()
logger = logging.getLogger("consensus")

# Directory to store generated output files temporarily
OUTPUT_DIR = "generated_outputs"
os.makedirs(OUTPUT_DIR, exist_ok=True)

SAMPLE_DIR = "sample_inputs"
os.makedirs(SAMPLE_DIR, exist_ok=True)

STALE_FILE_TIME = 24 * 60 * 60


def _sanitize_zip_name(name: object) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(name)).strip("_")


# def create_pipeline_zip(
#     cluster_df,
#     consensus_df,
#     df_purity_scores,
#     figures: dict[object, plt.Figure] | None = None,
#     dpi: int = 150,
# ) -> str:
#     """
#     Zips multiple dataframes and optional Matplotlib consensus heatmap PNGs together.
#     Returns the file path of the created zip archive.
#     """
#     os.makedirs(OUTPUT_DIR, exist_ok=True)
#     job_id = uuid.uuid4().hex[:10]
#     zip_filename = f"consensus_results_{job_id}.zip"
#     zip_filepath = os.path.join(OUTPUT_DIR, zip_filename)

#     with zipfile.ZipFile(
#         zip_filepath, "w", compression=zipfile.ZIP_DEFLATED
#     ) as zip_file:
#         # 1. Add Cluster Metrics CSV from DataFrame
#         cluster_csv = cluster_df.to_csv(index=False)
#         zip_file.writestr("cluster_metrics.csv", cluster_csv)

#         # 2. Add Consensus Sequences CSV from DataFrame
#         consensus_csv = consensus_df.to_csv()
#         zip_file.writestr("consensus_sequences.csv", consensus_csv)

#         # 3. Add Purity Scores CSV from DataFrame
#         df_purity_csv = df_purity_scores.to_csv(index=False)
#         zip_file.writestr("df_purity_scores.csv", df_purity_csv)

#         # 4. Add Matplotlib Heatmap PNGs directly from memory buffers
#         if figures:
#             for cluster_id, fig in figures.items():
#                 safe_id = _sanitize_zip_name(cluster_id)
#                 buf = io.BytesIO()
#                 try:
#                     fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight")
#                     buf.seek(0)
#                     zip_file.writestr(
#                         f"heatmaps/heatmap_cluster_{safe_id}.png",
#                         buf.getvalue(),
#                     )
#                 finally:
#                     buf.close()
#                     plt.close(fig)

#     return zip_filename


def create_pipeline_zip(
    cluster_df,
    consensus_df,
    df_purity_scores,
    figures: dict[object, plt.Figure] | None = None,
    logs: list[str] | None = None,
    dpi: int = 150,
) -> str:
    """
    Zips multiple dataframes, optional Matplotlib consensus heatmap PNGs,
    and optional run logs together.
    Returns the filename of the created zip archive.
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    job_id = uuid.uuid4().hex[:10]
    zip_filename = f"consensus_results_{job_id}.zip"
    zip_filepath = os.path.join(OUTPUT_DIR, zip_filename)

    with zipfile.ZipFile(
        zip_filepath, "w", compression=zipfile.ZIP_DEFLATED
    ) as zip_file:
        # 1. Add Cluster Metrics CSV from DataFrame
        cluster_csv = cluster_df.to_csv(index=False)
        zip_file.writestr("cluster_metrics.csv", cluster_csv)

        # 2. Add Consensus Sequences CSV from DataFrame
        consensus_csv = consensus_df.to_csv()
        zip_file.writestr("consensus_sequences.csv", consensus_csv)

        # 3. Add Purity Scores CSV from DataFrame
        df_purity_csv = df_purity_scores.to_csv(index=False)
        zip_file.writestr("df_purity_scores.csv", df_purity_csv)

        # 4. Add Matplotlib Heatmap PNGs directly from memory buffers
        if figures:
            for cluster_id, fig in figures.items():
                safe_id = _sanitize_zip_name(cluster_id)
                buf = io.BytesIO()
                try:
                    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight")
                    buf.seek(0)
                    zip_file.writestr(
                        f"heatmaps/heatmap_cluster_{safe_id}.png",
                        buf.getvalue(),
                    )
                finally:
                    buf.close()
                    plt.close(fig)

        # 5. Add run logs if provided
        if logs is not None:
            log_text = "\n".join(logs) + ("\n" if logs else "")
            zip_file.writestr("logs/pipeline_run.log", log_text.encode("utf-8"))

    return zip_filename

    # 3. Add Pipeline Log File
    # zip_file.writestr("execution_log.txt", log_text)

    # 4. (Optional) Add existing disk files, e.g., a README or summary figure
    # zip_file.write(filename="/path/to/summary.png", arcname="summary_plot.png")


def cleanup_file(file_path: str):
    """Deletes the file from disk if it exists."""
    if os.path.exists(file_path):
        try:
            os.remove(file_path)
        except Exception as e:
            print(f"Failed to delete temp file {file_path}: {e}")


def format_metadata_filters(metadata_filters):
    filters = {}
    for filt in metadata_filters:
        if filt.get("notNullOnly", False):
            filters[filt.get("column")] = {"not_null": True}
        else:
            filters[filt.get("column")] = filt.get("values")
    return filters


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/token")


class Token(BaseModel):
    access_token: str
    token_type: str


def verify_password(plain_password, stored_password):
    return plain_password == stored_password


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=15))
    to_encode.update({"exp": expire})

    # PyJWT encode (returns a string directly in PyJWT v2+)
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


async def get_current_user(token: str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        # PyJWT decode (validates expiration and signature automatically)
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except (
        jwt.PyJWTError
    ):  # Catches expired tokens, invalid signatures, malformed strings, etc.
        raise credentials_exception

    if username not in USERS:
        raise credentials_exception
    return username


@app.post("/api/token", response_model=Token)
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    user = USERS.get(form_data.username)
    if not user or not verify_password(form_data.password, user["password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user["username"]}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}


# @app.post("/api/consensus")
# async def run_consensus_analysis(
#     metadata_file: UploadFile = File(...),
#     counts_file: UploadFile = File(...),
#     genotype_file: UploadFile = File(...),
#     threshold: float = Form(0.85),
#     clustering_method: str = Form("ward"),
#     min_cluster_size: int = Form(3),
#     crop_name: str = Form("Wheat"),
#     pca_marker_percentage: float = Form(90.0),
#     metadata_filters: Optional[str] = Form(None),
# ):
#     current_user: str = Depends(get_current_user)
#     log_queue = asyncio.Queue()

#     async def event_generator():
#         # 1. Attach the custom log handler for this specific request
#         handler = QueueLogHandler(log_queue)
#         formatter = logging.Formatter("%(levelname)s: %(message)s")
#         handler.setFormatter(formatter)

#         # Attach to root or specific module logger so internal logging statements are captured
#         target_logger = logging.getLogger()
#         target_logger.addHandler(handler)
#         target_logger.setLevel(logging.INFO)

#         async def analysis_task():
#             try:
#                 target_logger.info("Reading uploaded files asynchronously...")
#                 target_logger.info(f"Metadata Filter: {metadata_filters}")
#                 filters = format_metadata_filters(json.loads(metadata_filters))
#                 target_logger.info(f"Formatted Metadata Filter: {filters}")
#                 target_logger.info(f"pca_perc: {pca_marker_percentage}")
#                 contents_metadata = await metadata_file.read()
#                 contents_counts = await counts_file.read()
#                 contents_genotype = await genotype_file.read()
#                 pca_markers_to_keep = pca_marker_percentage / 100
#                 target_logger.info(
#                     f"Starting consensus generation for {crop_name} (min_cluster_size={min_cluster_size})..."
#                 )

#                 # 2. Run your synchronous bioinformatics pipeline in a background thread
#                 graph_payload, result_df, consensus_df, df_purity_scores, heatmaps = (
#                     await asyncio.to_thread(
#                         vi_base.generate_consensus_sequences,
#                         metadata_file=io.BytesIO(contents_metadata),
#                         counts_file=io.BytesIO(contents_counts),
#                         genotype_file=io.BytesIO(contents_genotype),
#                         minimum_sample_size=min_cluster_size,
#                         pca_marker_percentage=pca_markers_to_keep,
#                         metaFilter=filters,
#                     )
#                 )

#                 # 3. Save the output file for download
#                 output_filename = "consensus_analysis_result.csv"

#                 zip_filename = create_pipeline_zip(
#                     result_df, consensus_df, df_purity_scores, heatmaps
#                 )

#                 target_logger.info("Pipeline execution successfully finished.")

#                 return {
#                     "status": "success",
#                     "graphs": graph_payload,
#                     "download_url": f"/api/download/{zip_filename}",
#                     "parameters_used": {
#                         "threshold": threshold,
#                         "clustering_method": clustering_method,
#                         "min_cluster_size": min_cluster_size,
#                         "crop_name": crop_name,
#                     },
#                 }

#             except Exception as e:
#                 target_logger.error(f"Analysis failed: {str(e)}")
#                 raise e
#             finally:
#                 # Clean up handler so logs don't persist across requests
#                 target_logger.removeHandler(handler)

#         # 5. Kick off the analysis task concurrently
#         task = asyncio.create_task(analysis_task())

#         # 6. Stream logs from the queue as they happen
#         while not task.done() or not log_queue.empty():
#             try:
#                 log_msg = await asyncio.wait_for(log_queue.get(), timeout=0.1)
#                 yield json.dumps({"type": "log", "message": log_msg}) + "\n"
#             except asyncio.TimeoutError:
#                 continue

#         # 7. Yield the final result packet once the task finishes successfully
#         try:
#             result = await task  # Now correctly evaluates to a Python dictionary
#             yield json.dumps(
#                 {
#                     "type": "result",
#                     "status": result["status"],
#                     "graphs": result["graphs"],
#                     "download_url": result["download_url"],
#                     "parameters_used": result["parameters_used"],
#                 }
#             ) + "\n"
#         except Exception:
#             yield json.dumps({"type": "result", "status": "failure"}) + "\n"

#     return StreamingResponse(event_generator(), media_type="application/x-ndjson")


@app.post("/api/consensus")
async def run_consensus_analysis(
    metadata_file: UploadFile = File(...),
    counts_file: UploadFile = File(...),
    genotype_file: UploadFile = File(...),
    threshold: float = Form(0.85),
    clustering_method: str = Form("ward"),
    min_cluster_size: int = Form(3),
    crop_name: str = Form("Wheat"),
    pca_marker_percentage: float = Form(90.0),
    metadata_filters: Optional[str] = Form(None),
    current_user: str = Depends(get_current_user),
):
    loop = asyncio.get_running_loop()
    log_queue: asyncio.Queue[str] = asyncio.Queue()
    run_logs: list[str] = []

    def push_log(msg: str) -> None:
        run_logs.append(msg)
        loop.call_soon_threadsafe(log_queue.put_nowait, msg)

    class RecordingQueueHandler(QueueLogHandler):
        def emit(self, record: logging.LogRecord) -> None:
            try:
                msg = self.format(record)
                push_log(msg)
            except Exception:
                self.handleError(record)

    async def event_generator():
        handler = RecordingQueueHandler(log_queue)
        formatter = logging.Formatter("%(asctime)s - %(levelname)s: %(message)s")
        handler.setFormatter(formatter)

        target_logger = logging.getLogger()
        previous_level = target_logger.level
        target_logger.addHandler(handler)
        if target_logger.level == logging.NOTSET or target_logger.level > logging.INFO:
            target_logger.setLevel(logging.INFO)

        async def analysis_task():
            push_log("INFO: Starting consensus analysis task...")

            filters = None
            if metadata_filters:
                raw_filters = json.loads(metadata_filters)
                filters = format_metadata_filters(raw_filters)

            contents_metadata = await metadata_file.read()
            contents_counts = await counts_file.read()
            contents_genotype = await genotype_file.read()
            pca_markers_to_keep = pca_marker_percentage / 100.0

            push_log(
                f"INFO: Running pipeline for {crop_name} (min_cluster_size={min_cluster_size})..."
            )

            graph_payload, result_df, consensus_df, df_purity_scores, heatmaps = (
                await asyncio.to_thread(
                    vi_base.generate_consensus_sequences,
                    metadata_file=io.BytesIO(contents_metadata),
                    counts_file=io.BytesIO(contents_counts),
                    genotype_file=io.BytesIO(contents_genotype),
                    minimum_sample_size=min_cluster_size,
                    pca_marker_percentage=pca_markers_to_keep,
                    metaFilter=filters,
                )
            )

            push_log("INFO: Pipeline finished; building output zip...")

            zip_filename = await asyncio.to_thread(
                create_pipeline_zip,
                result_df,
                consensus_df,
                df_purity_scores,
                heatmaps,
                run_logs,
            )

            push_log("INFO: Pipeline execution successfully finished.")

            return {
                "status": "success",
                "graphs": graph_payload,
                "download_url": f"/api/download/{zip_filename}",
                "parameters_used": {
                    "threshold": threshold,
                    "clustering_method": clustering_method,
                    "min_cluster_size": min_cluster_size,
                    "crop_name": crop_name,
                },
            }

        task = asyncio.create_task(analysis_task())

        try:
            while not task.done() or not log_queue.empty():
                try:
                    log_msg = await asyncio.wait_for(log_queue.get(), timeout=0.1)
                    yield json.dumps({"type": "log", "message": log_msg}) + "\n"
                except asyncio.TimeoutError:
                    continue

            result = await task
            yield json.dumps(
                {
                    "type": "result",
                    "status": result["status"],
                    "graphs": result["graphs"],
                    "download_url": result["download_url"],
                    "parameters_used": result["parameters_used"],
                }
            ) + "\n"
        except Exception as e:
            err_msg = f"ERROR: Analysis failed: {str(e)}"
            run_logs.append(err_msg)
            yield json.dumps({"type": "log", "message": err_msg}) + "\n"
            yield json.dumps(
                {"type": "result", "status": "failure", "error": str(e)}
            ) + "\n"
        finally:
            target_logger.removeHandler(handler)
            target_logger.setLevel(previous_level)

    return StreamingResponse(
        event_generator(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/download/{filename}")
async def download_zip(filename: str, background_tasks: BackgroundTasks):
    file_path = os.path.join(OUTPUT_DIR, filename)

    if not os.path.exists(file_path):
        return {"error": "File not found or already expired"}

    # Schedule the deletion task to run *after* the file streams to the user
    background_tasks.add_task(cleanup_file, file_path)

    return FileResponse(path=file_path, media_type="application/zip", filename=filename)


async def run_periodic_cleanup():
    """Continuously runs the file cleanup every 24 hours."""
    while True:
        try:
            if os.path.exists(OUTPUT_DIR):
                now = time.time()
                for filename in os.listdir(OUTPUT_DIR):
                    if filename.endswith(".zip") or filename.endswith(".csv"):
                        file_path = os.path.join(OUTPUT_DIR, filename)

                        # Check if file age is greater than 2 hours
                        if os.path.isfile(file_path) and (
                            now - os.path.getmtime(file_path) > STALE_FILE_TIME
                        ):
                            try:
                                os.path.remove(file_path)
                            except Exception as e:
                                # Handle file locks or permission errors gracefully
                                print(f"Could not remove {filename}: {e}")
        except Exception as e:
            print(f"Error in cleanup task: {e}")

        # Wait for 24 hours before running the cleanup again
        await asyncio.sleep(STALE_FILE_TIME)


@app.on_event("startup")
async def startup_event():
    """Starts the background cleanup loop when FastAPI starts up."""
    asyncio.create_task(run_periodic_cleanup())


# @app.on_event("startup")
# async def cleanup_old_output_files():
#     """Purges any leftover zip files older than 2 hours upon server startup."""
#     if not os.path.exists(OUTPUT_DIR):
#         return

#     now = time.time()
#     two_hours_in_seconds = 2 * 60 * 60

#     for filename in os.listdir(OUTPUT_DIR):
#         if filename.endswith(".zip") or filename.endswith(".csv"):
#             file_path = os.path.join(OUTPUT_DIR, filename)
#             # Check file age
#             if os.path.isfile(file_path) and (
#                 now - os.path.getmtime(file_path) > two_hours_in_seconds
#             ):
#                 try:
#                     os.remove(file_path)
#                 except Exception:
#                     pass


@app.post("/api/purity")
async def run_purity_pipeline(
    metadata_file: UploadFile = File(...),
    consensus_file: UploadFile = File(...),
    genotype_file: UploadFile = File(...),
    selected_columns: Optional[str] = Form(None),
):
    current_user: str = Depends(get_current_user)
    log_queue = asyncio.Queue()

    async def event_generator():
        # 1. Attach the custom log handler for this specific request
        handler = QueueLogHandler(log_queue)
        formatter = logging.Formatter("%(levelname)s: %(message)s")
        handler.setFormatter(formatter)

        # Attach to root or specific module logger so internal logging statements are captured
        target_logger = logging.getLogger()
        target_logger.addHandler(handler)
        target_logger.setLevel(logging.INFO)

        async def analysis_task():
            try:
                # 1. Log file receipt
                target_logger.info("Recieved input files:")
                target_logger.info(f"Metadata file: {metadata_file.filename}")
                target_logger.info(f"Consensus file: {consensus_file.filename}")
                target_logger.info(f"Sample file: {genotype_file.filename}")
                target_logger.info(f"Selected Columns: {selected_columns}")
                selected_columns_formatted = json.loads(selected_columns)
                contents_metadata = await metadata_file.read()
                contents_consensus = await consensus_file.read()
                contents_genotype = await genotype_file.read()
                df = await asyncio.to_thread(
                    vi_base.calculate_purity,
                    metadata_file=io.BytesIO(contents_metadata),
                    consensus_file=io.BytesIO(contents_consensus),
                    sample_file=io.BytesIO(contents_genotype),
                    selected_columns=selected_columns_formatted,
                )
                # await asyncio.sleep(0.4)

                # Load underlying dataset (replace with your custom pipeline execution logic)
                # df = pd.read_excel(os.path.join(SAMPLE_DIR, "data_v2.xlsx"))
                target_logger.info(
                    f"Successfully loaded {len(df)} records. Computing Purity Indexes"
                )

                # await asyncio.sleep(0.6)

                # Helper: Assign Purity Class
                def assign_class(val):
                    if pd.isna(val):
                        return None
                    if val >= 95:
                        return "A"
                    if val >= 90:
                        return "B"
                    if val >= 80:
                        return "C"
                    return "D"

                df["Purity Class"] = df["Purity Index"].apply(assign_class)

                job_id = uuid.uuid4().hex[:10]
                output_filename = f"purities_{job_id}.csv"
                output_path = os.path.join(OUTPUT_DIR, output_filename)
                df.to_csv(output_path, index=False)

                # Clean NaNs for JSON transmission
                records = df.replace({np.nan: None}).to_dict(orient="records")
                categorical_columns = []
                filter_options = {}

                for col in df.columns:
                    # Exclude key metrics, scores, and primary sample IDs from being treated as categorical filters
                    if col in ["Purity Index", "Purity Class", "DArT Sample ID"]:
                        continue

                    # Check if the user explicitly selected this column on the frontend
                    is_user_selected = selected_columns and col in selected_columns

                    # Check if column is string, categorical, low-cardinality, or user-selected
                    is_categorical = (
                        is_user_selected
                        or df[col].dtype == "object"
                        or pd.api.types.is_categorical_dtype(df[col])
                        or df[col].nunique() < 50
                    )

                    # Ensure it's not a unique row identifier (where every single row has a distinct value)
                    # Allow 1-value columns if the user explicitly selected them.
                    valid_cardinality = is_user_selected or (
                        0 < df[col].nunique() < len(df)
                    )

                    if is_categorical and valid_cardinality:
                        unique_vals = sorted(
                            [str(x) for x in df[col].dropna().unique()]
                        )
                        if col not in categorical_columns:
                            categorical_columns.append(col)
                            filter_options[col] = unique_vals
                target_logger.info(
                    "Pipeline execution completed successfully. Rendering dashboard..."
                )

                target_logger.info(f"Categorical columns: {categorical_columns}")
                target_logger.info(f"Filter options: {filter_options}")
                await asyncio.sleep(0.3)

                return {
                    "status": "success",
                    "graphs": records,
                    "download_url": f"/api/download/{output_filename}",
                    "parameters_used": {
                        "metadata": metadata_file.filename,
                        "consensus": consensus_file.filename,
                        "genotype": genotype_file.filename,
                    },
                    "categorical_columns": categorical_columns,  # e.g. ["Study", "Sample Type", "Year", "Tissue"]
                    "filter_options": filter_options,
                }
            except Exception as e:
                target_logger.error(f"Analysis failed: {str(e)}")
                raise e
            finally:
                # Clean up handler so logs don't persist across requests
                target_logger.removeHandler(handler)
                # 5. Kick off the analysis task concurrently

        task = asyncio.create_task(analysis_task())

        # 6. Stream logs from the queue as they happen
        while not task.done() or not log_queue.empty():
            try:
                log_msg = await asyncio.wait_for(log_queue.get(), timeout=0.1)
                yield json.dumps({"type": "log", "message": log_msg}) + "\n"
            except asyncio.TimeoutError:
                continue

        # 7. Yield the final result packet once the task finishes successfully
        try:
            result = await task  # Now correctly evaluates to a Python dictionary
            yield json.dumps(
                {
                    "type": "result",
                    "status": result["status"],
                    "graphs": result["graphs"],
                    "parameters_used": result["parameters_used"],
                    "categorical_columns": result["categorical_columns"],
                    "filter_options": result["filter_options"],
                    "download_url": result["download_url"],
                }
            ) + "\n"
        except Exception:
            yield json.dumps({"type": "result", "status": "failure"}) + "\n"

    return StreamingResponse(event_generator(), media_type="application/x-ndjson")
