from scipy.spatial.distance import hamming
from hdbscan import HDBSCAN
from scipy.stats import entropy
import pandas as pd
import logging
import numpy as np
from scipy.spatial.distance import cdist
import plotly.graph_objects as go
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.patches import Patch
from itertools import islice


def calculate_purity_matrix(raw, consensus):
    # 1. If they are pandas DataFrames, drop non-numeric columns/indices if any exist,
    # then convert to numpy arrays and cast to float/int.
    if hasattr(raw, "to_numpy"):
        raw_matrix = raw.to_numpy()
    else:
        raw_matrix = np.array(raw)

    if hasattr(consensus, "to_numpy"):
        consensus_matrix = consensus.to_numpy()
    else:
        consensus_matrix = np.array(consensus)

    # 2. Force conversion to numeric (handles strings representing numbers or NaNs)
    raw_matrix = raw_matrix.astype(float)
    consensus_matrix = consensus_matrix.astype(float)

    # 3. Compute Hamming distances safely
    hamming_distances = cdist(raw_matrix, consensus_matrix, metric="hamming")

    # Purity percentage is (1 - hamming_distance) * 100
    purity_matrix = (1.0 - hamming_distances) * 100

    return purity_matrix


def calculate_purity_by_name(line_series, consensus_series):
    """
    Compares a line's genotypes against a consensus cluster and
    returns the purity percentage.
    """
    # Filter out missing data/NaNs so we only compare overlapping valid markers
    valid_mask = line_series.notna() & consensus_series.notna()
    line_valid = line_series[valid_mask]
    consensus_valid = consensus_series[valid_mask]

    if len(line_valid) == 0:
        return 0.0  # No overlapping markers

    # 1.0 - hamming distance = proportion of identical markers
    purity_proportion = 1.0 - hamming(line_valid, consensus_valid)
    return purity_proportion * 100


def optimize_hdbscan(embedding):
    best_score = -1
    best_size = 5

    # Test min_cluster_sizes from 5 to 50
    for size in range(5, 51, 5):
        clusterer = HDBSCAN(min_cluster_size=size).fit(embedding)

        # HDBSCAN provides a built-in validity metric for density
        score = clusterer.relative_validity_

        if score > best_score:
            best_score = score
            best_size = size

    print(f"Optimal min_cluster_size found: {best_size} (Score: {best_score:.3f})")
    return best_size


## Mostly functional except for recall calculation
def get_cluster_metrics(data, total_class_counts):
    def calculate_cluster_metrics(cluster_df):
        cluster_size = len(cluster_df)

        # 1. Replace whitespace/empty strings with NaN, then drop all NaNs
        valid_varieties = (
            cluster_df["variety"].replace(r"^\s*$", np.nan, regex=True).dropna()
        )

        ignored_classes = ["Group 0", 0, "0", "Unknown", "Unlabeled"]
        valid_varieties = valid_varieties[~valid_varieties.isin(ignored_classes)]

        class_counts = valid_varieties.value_counts()

        # 3. Handle clusters with no valid non-ignored varieties
        if class_counts.empty:
            majority_class = "Unlabeled"
            majority_count = 0
            purity = 0.0
            ent = 0.0
            recall = 0.0
        else:
            majority_class = class_counts.idxmax()
            majority_count = class_counts.max()

            purity = (majority_count / cluster_size) * 100
            ent = entropy(class_counts, base=2)

            total_majority_in_dataset = total_class_counts.get(majority_class, 0)
            recall = (
                (majority_count / total_majority_in_dataset) * 100
                if total_majority_in_dataset > 0
                else 0.0
            )

        return pd.Series(
            {
                "Size": cluster_size,
                "Majority_Class": majority_class,
                "Purity_%": purity,
                "Entropy": ent,
                "Recall_%": recall,
            }
        )

    # 4. Group by the Cluster Label and apply the function
    cluster_summary = (
        data.groupby("cluster").apply(calculate_cluster_metrics).reset_index()
    )

    # Round the numbers for clean reading
    cluster_summary = cluster_summary.round(
        {"Purity_%": 2, "Entropy": 3, "Recall_%": 2}
    )

    return cluster_summary


def plot_cluster_metrics(data, output_file):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(10, 6))

    # Scatter plot: Size -> marker size, Entropy -> color
    scatter = ax.scatter(
        data["Purity_%"],
        data["Recall_%"],
        s=data["Size"] * 15,  # Bubble size scaling
        c=data["Entropy"],  # Color mapping
        cmap="viridis_r",
        alpha=0.7,
        edgecolors="black",
        linewidth=1,
    )

    # Label points with majority class name and cluster ID
    for _, row in data.iterrows():
        ax.annotate(
            f"C{int(row['cluster'])}: {row['Majority_Class']}",
            (row["Purity_%"], row["Recall_%"]),
            xytext=(5, 5),
            textcoords="offset points",
            fontsize=8,
        )

    cbar = plt.colorbar(scatter)
    cbar.set_label("Entropy (Lower is better)")

    ax.set_xlabel("Group Assignment Purity % (assumed by 'reference')")
    ax.set_ylabel("Recall (%)")
    ax.set_title("Group Assignment Quality (Bubble Size = Cluster Size)")
    ax.grid(True, linestyle="--", alpha=0.5)

    plt.tight_layout()
    plt.savefig(output_file, dpi=300)


def create_cluster_metrics_payload(data):
    # Note: Matplotlib 's' parameter represents area, whereas Plotly marker 'size'
    # represents diameter in pixels. Adjust the multiplier (e.g., * 2) as needed
    # for optimal bubble sizing on the web canvas.
    sizes = (data["Size"] * 2).tolist()

    # Create label strings matching your annotation format: "C{cluster}: {Majority_Class}"
    text_labels = [
        f"C{int(row['cluster'])}: {row['Majority_Class']}" for _, row in data.iterrows()
    ]

    trace = {
        "x": data["Purity_%"].tolist(),
        "y": data["Recall_%"].tolist(),
        "customdata": data["Size"].tolist(),
        "mode": "markers+text",
        "type": "scatter",
        "text": text_labels,
        "textposition": "top right",
        "textfont": {"size": 10, "color": "#333333"},
        "hovertemplate": (
            "<b>Cluster %{text}</b><br>"
            "Size: %{customdata}<br>"
            "Purity: %{x:.1f}%<br>"
            "Recall: %{y:.1f}%<br>"
            "Entropy: %{marker.color:.3f}"
            "<extra></extra>"
        ),
        "marker": {
            "size": sizes,
            "color": data["Entropy"].tolist(),
            "colorscale": "Viridis",
            "reversescale": True,  # Equivalent to matplotlib's 'viridis_r'
            "showscale": True,
            "colorbar": {"title": {"text": "Entropy"}},
            "opacity": 0.7,
            "line": {"color": "black", "width": 1},
        },
        "name": "Clusters",
    }

    layout = {
        "xaxis": {
            "title": {"text": "Group Assignment Purity % (assumed by 'reference')"},
            "showgrid": True,
            "gridcolor": "rgba(0,0,0,0.1)",
            "zeroline": False,
            "automargin": True,  # Automatically adjusts spacing for tick labels
        },
        "yaxis": {
            "title": {"text": "Recall (%)"},
            "showgrid": True,
            "gridcolor": "rgba(0,0,0,0.1)",
            "zeroline": False,
            "automargin": True,  # Automatically adjusts spacing for tick labels
        },
        # Tighter margins to remove excess outer whitespace
        "margin": {"t": 40, "l": 50, "r": 30, "b": 40},
        "hovermode": "closest",
    }

    return {
        "id": "cluster_metrics",
        "title": "Cluster Metrics",
        "data": [trace],
        "layout": layout,
    }


def _clean_geno_df(df: pd.DataFrame) -> pd.DataFrame:
    # Convert None/NaN/pd.NA cleanly to "MISSING" strings so lookups never return None
    return df.where(pd.notna(df), "MISSING").astype(str)


## Functioning vertical layout
## My choice for what should be but ya no
# def build_consensus_heatmaps(
#     df_geno_t: pd.DataFrame,
#     consensus_matrix_t: pd.DataFrame,
#     group_assignments: pd.DataFrame,
#     sample_id_col: str,
#     sort_descending: bool = True,
#     max_width: float = 16.0,
#     row_height: float = 0.32,
# ) -> dict[object, plt.Figure]:
#     """
#     Builds one Matplotlib Figure per consensus sequence showing consensus matches
#     for ONLY the lines assigned to that cluster:
#       - Blue (1): matches the cluster's consensus marker
#       - Red (0): does not match the cluster's consensus marker

#     Rows are ordered top-to-bottom:
#       1. Consensus sequence
#       2. Lines assigned to the current cluster (ordered by purity_pct)
#     """
#     geno_clean = _clean_geno_df(df_geno_t)
#     cons_clean = _clean_geno_df(consensus_matrix_t)

#     cluster_map = {
#         k: v
#         for k, v in zip(
#             group_assignments[sample_id_col],
#             group_assignments["cluster"],
#         )
#         if pd.notna(k) and pd.notna(v)
#     }

#     valid_lines = [lid for lid in geno_clean.index if lid in cluster_map]
#     if not valid_lines or cons_clean.empty:
#         return {}

#     cols = geno_clean.columns
#     geno_sub = geno_clean.loc[valid_lines, cols]
#     cons_sub = cons_clean.reindex(columns=cols, fill_value="MISSING")

#     unique_alleles = pd.unique(
#         pd.concat([geno_sub.stack(), cons_sub.stack()], ignore_index=True)
#     )
#     alleles = [str(a) for a in unique_alleles]
#     if "MISSING" not in alleles:
#         alleles.append("MISSING")
#     allele_to_num = {allele: idx for idx, allele in enumerate(alleles)}
#     missing_idx = allele_to_num["MISSING"]

#     geno_num_arr = geno_sub.apply(
#         lambda s: s.map(allele_to_num).fillna(missing_idx).astype(int)
#     ).to_numpy(dtype=int)
#     cons_num_df = cons_sub.apply(
#         lambda s: s.map(allele_to_num).fillna(missing_idx).astype(int)
#     )

#     line_pos = {lid: i for i, lid in enumerate(valid_lines)}
#     assigned_series = pd.Series(
#         [cluster_map[lid] for lid in valid_lines], index=valid_lines
#     )

#     cmap = ListedColormap(["red", "blue"])
#     norm = BoundaryNorm([-0.5, 0.5, 1.5], cmap.N)

#     legend_handles = [
#         Patch(facecolor="blue", edgecolor="black", linewidth=0.5, label="Match"),
#         Patch(facecolor="red", edgecolor="black", linewidth=0.5, label="Mismatch"),
#     ]

#     figures: dict[object, plt.Figure] = {}
#     n_cols = len(cols)

#     for cluster_id, cons_orig_row in consensus_matrix_t.iterrows():
#         if cluster_id not in cons_sub.index:
#             continue

#         # Only lines assigned to this cluster
#         in_cluster_mask = assigned_series == cluster_id
#         cluster_line_ids = assigned_series.index[in_cluster_mask].tolist()
#         if not cluster_line_ids:
#             continue

#         purity_vals = [
#             float(
#                 val
#                 if (val := calculate_purity_by_name(df_geno_t.loc[lid], cons_orig_row))
#                 is not None
#                 and not pd.isna(val)
#                 else 0.0
#             )
#             for lid in cluster_line_ids
#         ]
#         purity_s = pd.Series(purity_vals, index=cluster_line_ids)

#         ordered_ids = purity_s.index[
#             np.argsort((-1 if sort_descending else 1) * purity_s.to_numpy())
#         ].tolist()
#         ordered_idx = [line_pos[lid] for lid in ordered_ids]

#         cons_row_arr = cons_num_df.loc[cluster_id].to_numpy(dtype=int)
#         lines_row_arr = geno_num_arr[ordered_idx]

#         cons_match = (cons_row_arr == cons_row_arr).astype(int)
#         lines_match = (lines_row_arr == cons_row_arr).astype(int)

#         match_matrix = np.vstack([cons_match, lines_match])
#         row_labels = [f"CONSENSUS ({cluster_id})"] + [
#             f"{lid} ({purity_s.loc[lid]:.1f}%)" for lid in ordered_ids
#         ]

#         fig_height = max(4.5, min(40.0, row_height * len(row_labels) + 2.0))
#         fig, ax = plt.subplots(figsize=(max_width, fig_height))

#         ax.imshow(
#             match_matrix,
#             aspect="auto",
#             cmap=cmap,
#             norm=norm,
#             interpolation="nearest",
#         )

#         y_step = max(1, len(row_labels) // 80)
#         y_ticks = np.arange(0, len(row_labels), y_step)
#         ax.set_yticks(y_ticks)
#         ax.set_yticklabels([row_labels[i] for i in y_ticks], fontsize=8)

#         x_step = max(1, n_cols // 40)
#         x_ticks = np.arange(0, n_cols, x_step)
#         ax.set_xticks(x_ticks)
#         ax.set_xticklabels(
#             [str(cols[i]) for i in x_ticks],
#             rotation=90,
#             fontsize=8,
#         )

#         # Divider separating consensus row (row 0) from cluster member rows
#         ax.axhline(y=0.5, color="white", linewidth=2.0, linestyle="--")

#         ax.set_title(
#             f"Consensus Match Heatmap — Cluster {cluster_id} (Cluster Lines Only)",
#             fontsize=12,
#             pad=10,
#         )
#         ax.set_xlabel("Loci / Markers")
#         ax.set_ylabel("Lines (Consensus → Cluster Members)")

#         ax.legend(
#             handles=legend_handles,
#             title="Consensus Status",
#             bbox_to_anchor=(1.01, 1.0),
#             loc="upper left",
#             borderaxespad=0.0,
#             fontsize=8,
#             title_fontsize=9,
#         )

#         fig.tight_layout()
#         figures[cluster_id] = fig

#     return figures


def _build_line_label_map(
    line_ids: list[object],
    metadata_df: pd.DataFrame | None,
    sample_id_col: str,
    metadata_id_col: str | None = None,
    label_cols: tuple[str, ...] = ("Reference", "Provider", "DArT Sample ID"),
) -> dict[object, str]:
    """Maps sample IDs to 'Reference - Location - Dart Sample ID' using available columns."""
    default_map = {lid: str(lid) for lid in line_ids}
    if metadata_df is None or metadata_df.empty:
        logging.warning("The metadata dataframe is not specified..")
        return default_map

    meta = metadata_df.copy()
    id_col = metadata_id_col or sample_id_col

    if id_col and id_col in meta.columns:
        meta = meta.dropna(subset=[id_col]).drop_duplicates(
            subset=[id_col], keep="first"
        )
        meta = meta.set_index(id_col)
    else:
        meta = meta[~meta.index.isna()]
        meta = meta[~meta.index.duplicated(keep="first")]

    available_cols = [col for col in label_cols if col in meta.columns or col == id_col]

    logging.info(f"Available cols is: {available_cols}")
    if not available_cols:
        logging.warning(
            f"Selected columns not available for heatmap.. Using default output"
        )
        return default_map

    label_map: dict[object, str] = {}
    for lid in line_ids:
        if lid not in meta.index:
            label_map[lid] = str(lid)
            continue

        row = meta.loc[lid]
        parts: list[str] = []
        for col in available_cols:
            val = lid if col == id_col else row[col]
            if val is not None and pd.notna(val):
                text = str(val).strip()
                if text and text.lower() != "nan":
                    parts.append(text)

        label_map[lid] = " - ".join(parts) if parts else str(lid)

    logging.info("Sample renamed heatmap items")
    for key, value in islice(label_map.items(), 5):
        logging.info(f"{key}: {value}")
    return label_map


def build_consensus_heatmaps(
    df_geno_t: pd.DataFrame,
    consensus_matrix_t: pd.DataFrame,
    group_assignments: pd.DataFrame,
    sample_id_col: str,
    metadata_df: pd.DataFrame | None = None,
    metadata_id_col: str | None = None,
    label_cols: tuple[str, ...] = ("Reference", "Provider", "DArT Sample ID"),
    sort_descending: bool = True,
    max_width: float = 16.0,
    row_height: float = 0.28,
    col_width: float = 0.35,
) -> dict[object, plt.Figure]:
    """
    Builds one Matplotlib Figure per consensus sequence showing consensus matches
    for ONLY the lines assigned to that cluster (transposed: markers on Y, lines on X):
    - Blue (1): matches the cluster's consensus marker
    - Red (0): does not match the cluster's consensus marker

    Columns are ordered left-to-right:
    1. Consensus sequence
    2. Lines assigned to the current cluster (ordered by purity_pct)
    """
    geno_clean = _clean_geno_df(df_geno_t)
    cons_clean = _clean_geno_df(consensus_matrix_t)

    cluster_map = {
        k: v
        for k, v in zip(
            group_assignments[sample_id_col],
            group_assignments["cluster"],
        )
        if pd.notna(k) and pd.notna(v)
    }

    valid_lines = [lid for lid in geno_clean.index if lid in cluster_map]
    if not valid_lines or cons_clean.empty:
        return {}
    logging.info(f"Sample ID col: {sample_id_col}")
    line_label_map = _build_line_label_map(
        line_ids=valid_lines,
        metadata_df=metadata_df,
        sample_id_col=sample_id_col,
        metadata_id_col=sample_id_col,
        label_cols=label_cols,
    )

    cols = geno_clean.columns
    geno_sub = geno_clean.loc[valid_lines, cols]
    cons_sub = cons_clean.reindex(columns=cols, fill_value="MISSING")

    unique_alleles = pd.unique(
        pd.concat([geno_sub.stack(), cons_sub.stack()], ignore_index=True)
    )
    alleles = [str(a) for a in unique_alleles]
    if "MISSING" not in alleles:
        alleles.append("MISSING")
    allele_to_num = {allele: idx for idx, allele in enumerate(alleles)}
    missing_idx = allele_to_num["MISSING"]

    geno_num_arr = geno_sub.apply(
        lambda s: s.map(allele_to_num).fillna(missing_idx).astype(int)
    ).to_numpy(dtype=int)
    cons_num_df = cons_sub.apply(
        lambda s: s.map(allele_to_num).fillna(missing_idx).astype(int)
    )

    line_pos = {lid: i for i, lid in enumerate(valid_lines)}
    assigned_series = pd.Series(
        [cluster_map[lid] for lid in valid_lines], index=valid_lines
    )

    cmap = ListedColormap(["red", "blue"])
    norm = BoundaryNorm([-0.5, 0.5, 1.5], cmap.N)

    legend_handles = [
        Patch(facecolor="blue", edgecolor="black", linewidth=0.5, label="Match"),
        Patch(facecolor="red", edgecolor="black", linewidth=0.5, label="Mismatch"),
    ]

    figures: dict[object, plt.Figure] = {}
    n_markers = len(cols)
    y_labels = [str(c) for c in cols]

    for cluster_id, cons_orig_row in consensus_matrix_t.iterrows():
        if cluster_id not in cons_sub.index:
            continue

        in_cluster_mask = assigned_series == cluster_id
        cluster_line_ids = assigned_series.index[in_cluster_mask].tolist()
        if not cluster_line_ids:
            continue

        purity_vals = [
            float(
                val
                if (val := calculate_purity_by_name(df_geno_t.loc[lid], cons_orig_row))
                is not None
                and not pd.isna(val)
                else 0.0
            )
            for lid in cluster_line_ids
        ]
        purity_s = pd.Series(purity_vals, index=cluster_line_ids)

        ordered_ids = purity_s.index[
            np.argsort((-1 if sort_descending else 1) * purity_s.to_numpy())
        ].tolist()
        ordered_idx = [line_pos[lid] for lid in ordered_ids]

        cons_row_arr = cons_num_df.loc[cluster_id].to_numpy(dtype=int)
        lines_row_arr = geno_num_arr[ordered_idx]

        cons_match = (cons_row_arr == cons_row_arr).astype(int)
        lines_match = (lines_row_arr == cons_row_arr).astype(int)

        # Shape before .T: (1 + n_lines, n_markers) -> after .T: (n_markers, 1 + n_lines)
        match_matrix_t = np.vstack([cons_match, lines_match]).T
        x_labels = [f"CONSENSUS ({cluster_id})"] + [
            f"{line_label_map[lid]} ({purity_s.loc[lid]:.1f}%)" for lid in ordered_ids
        ]

        fig_width = max(6.0, min(max_width, col_width * len(x_labels) + 2.5))
        fig_height = max(4.5, min(40.0, row_height * n_markers + 2.5))
        fig, ax = plt.subplots(figsize=(fig_width, fig_height))

        ax.imshow(
            match_matrix_t,
            aspect="auto",
            cmap=cmap,
            norm=norm,
            interpolation="nearest",
        )

        y_step = max(1, n_markers // 80)
        y_ticks = np.arange(0, n_markers, y_step)
        ax.set_yticks(y_ticks)
        ax.set_yticklabels([y_labels[i] for i in y_ticks], fontsize=8)

        x_step = max(1, len(x_labels) // 60)
        x_ticks = np.arange(0, len(x_labels), x_step)
        ax.set_xticks(x_ticks)
        ax.set_xticklabels(
            [x_labels[i] for i in x_ticks],
            rotation=90,
            fontsize=8,
        )

        # Divider separating consensus column (col 0) from cluster member columns
        ax.axvline(x=0.5, color="white", linewidth=2.0, linestyle="--")

        ax.set_title(
            f"Consensus Match Heatmap — Cluster {cluster_id} (Cluster Lines Only)",
            fontsize=12,
            pad=10,
        )
        ax.set_xlabel("Lines (Consensus → Cluster Members)")
        ax.set_ylabel("Loci / Markers")

        ax.legend(
            handles=legend_handles,
            title="Consensus Status",
            bbox_to_anchor=(1.01, 1.0),
            loc="upper left",
            borderaxespad=0.0,
            fontsize=8,
            title_fontsize=9,
        )

        fig.tight_layout()
        figures[cluster_id] = fig

    return figures
