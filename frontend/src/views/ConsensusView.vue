<template>
  <!-- <div class="space-y-6"> -->
  <div class="w-full px-3 sm:px-6 lg:px-8 py-4 space-y-6">
    <div>
      <h2 class="text-2xl font-bold text-stone-900">
        Consensus Sequence Generator
      </h2>
      <p class="text-sm text-stone-500 mt-1">
        Establish baseline genetic profiles for crop varieties from dart
        sequencing datasets.
      </p>
    </div>

    <form
      @submit.prevent="runConsensusPipeline"
      class="bg-white rounded-xl shadow-xs border border-stone-200 p-6 space-y-6"
    >
      <!-- General Parameters Group -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-5">
        <div>
          <label class="block text-sm font-semibold text-stone-700 mb-1"
            >Crop Name</label
          >
          <input
            v-model="form.cropName"
            type="text"
            placeholder="e.g. Wheat"
            class="w-full rounded-lg border-stone-300 shadow-xs focus:border-emerald-500 focus:ring-emerald-500 p-2 border"
          />
        </div>

        <div>
          <label class="block text-sm font-semibold text-stone-700 mb-1"
            >Minimum Cluster Size</label
          >
          <input
            v-model.number="form.minClusterSize"
            type="number"
            min="0"
            placeholder="Default: 3"
            class="w-full rounded-lg border-stone-300 shadow-xs focus:border-emerald-500 focus:ring-emerald-500 p-2 border"
          />
        </div>
      </div>

      <!-- DArT Files Sub-Section Group -->
      <div class="bg-stone-50 border border-stone-200 rounded-lg p-5 space-y-4">
        <div class="border-b border-stone-200 pb-2">
          <h3
            class="text-sm font-bold text-emerald-800 uppercase tracking-wider"
          >
            DArT Files
          </h3>
          <p class="text-xs text-stone-500">
            Upload your genetic sequence data.
          </p>
        </div>

        <div class="grid grid-cols-1 gap-4">
          <!-- Metadata File -->
          <div>
            <label class="block text-xs font-semibold text-stone-600 mb-1"
              >1. Metadata File (.csv)</label
            >
            <input
              type="file"
              @change="handleMetadataUpload($event, 'metadata')"
              accept=".csv"
              class="w-full text-sm block file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-xs file:font-semibold file:bg-emerald-50 file:text-emerald-700 hover:file:bg-emerald-100 border border-stone-300 rounded-lg p-1 bg-white"
            />
          </div>

          <!-- Counts File -->
          <div>
            <label class="block text-xs font-semibold text-stone-600 mb-1"
              >2. Counts File (.csv)</label
            >
            <input
              type="file"
              @change="handleFileUpload($event, 'counts')"
              accept=".csv"
              class="w-full text-sm block file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-xs file:font-semibold file:bg-emerald-50 file:text-emerald-700 hover:file:bg-emerald-100 border border-stone-300 rounded-lg p-1 bg-white"
            />
          </div>

          <!-- Genotype File -->
          <div>
            <label class="block text-xs font-semibold text-stone-600 mb-1"
              >3. Genotype File (.csv)</label
            >
            <input
              type="file"
              @change="handleFileUpload($event, 'genotype')"
              class="w-full text-sm block file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-xs file:font-semibold file:bg-emerald-50 file:text-emerald-700 hover:file:bg-emerald-100 border border-stone-300 rounded-lg p-1 bg-white"
            />
          </div>
        </div>
      </div>
      <!-- ADVANCED MODE TOGGLE -->
      <div class="border-t border-stone-200 pt-4 mt-4">
        <button
          type="button"
          @click="form.showAdvanced = !form.showAdvanced"
          class="flex items-center justify-between w-full text-xs font-semibold text-stone-700 uppercase tracking-wider hover:text-stone-900 transition-colors"
        >
          <span>Advanced Configuration</span>
          <span class="text-amber-600 font-bold">{{
            form.showAdvanced ? "[-] Hide" : "[+] Show"
          }}</span>
        </button>

        <!-- COLLAPSIBLE ADVANCED PANEL -->
        <div
          v-if="form.showAdvanced"
          class="mt-4 p-4 bg-stone-50 rounded-lg border border-stone-200 space-y-4"
        >
          <!-- 1. PCA Marker Percentage Slider -->
          <div>
            <label class="block text-xs font-medium text-stone-700 mb-1">
              PCA Markers to Keep (%):
              <span class="font-bold text-amber-700"
                >{{ form.pcaMarkerPercentage }}%</span
              >
            </label>
            <input
              type="range"
              min="10"
              max="100"
              step="5"
              v-model.number="form.pcaMarkerPercentage"
              class="w-full accent-amber-600 cursor-pointer"
            />
            <span class="text-[10px] text-stone-500"
              >Filter out low-variance markers before running dimensionality
              reduction.</span
            >
          </div>

          <!-- DYNAMIC MULTI-COLUMN FILTERS -->
          <div class="space-y-3">
            <div
              class="flex items-center justify-between border-b border-stone-200 pb-1"
            >
              <h5
                class="text-xs font-semibold text-stone-800 uppercase tracking-wider"
              >
                Metadata Subset Filters
              </h5>
              <button
                type="button"
                @click="addFilter"
                class="text-xs bg-amber-600 hover:bg-amber-700 text-white font-medium px-2.5 py-1 rounded transition-colors"
              >
                + Add Filter Rule
              </button>
            </div>

            <div
              v-if="form.filters.length === 0"
              class="text-xs text-stone-400 italic py-2"
            >
              No filters applied. All samples will be included. Click "+ Add
              Filter Rule" to filter by metadata columns.
            </div>

            <!-- Filter Rules List -->
            <div
              v-for="(filter, index) in form.filters"
              :key="index"
              class="p-3 bg-white rounded-md border border-stone-200 space-y-3 shadow-xs"
            >
              <div class="flex items-center justify-between">
                <span class="text-[11px] font-bold text-stone-600 uppercase"
                  >Filter Rule #{{ index + 1 }}</span
                >
                <button
                  type="button"
                  @click="removeFilter(index)"
                  class="text-red-500 hover:text-red-700 text-xs font-semibold px-1.5 py-0.5 rounded transition-colors"
                >
                  ✕ Remove
                </button>
              </div>

              <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <!-- Select Column -->
                <div>
                  <label
                    class="block text-[11px] font-medium text-stone-700 mb-1"
                    >Column</label
                  >
                  <select
                    v-model="filter.column"
                    @change="onFilterColumnChange(filter)"
                    class="w-full text-xs border border-stone-300 rounded-md p-1.5 bg-white focus:ring-1 focus:ring-amber-500"
                  >
                    <option value="">-- Select Column --</option>
                    <option
                      v-for="col in form.availableColumns"
                      :key="col"
                      :value="col"
                    >
                      {{ col }}
                    </option>
                  </select>
                </div>

                <!-- Match Type: Multi-select OR Not Null Checkbox -->
                <div>
                  <div class="flex items-center justify-between mb-1">
                    <label class="block text-[11px] font-medium text-stone-700"
                      >Target Items</label
                    >

                    <!-- Not Null Checkbox Toggle -->
                    <label
                      class="flex items-center space-x-1.5 cursor-pointer select-none"
                    >
                      <input
                        type="checkbox"
                        v-model="filter.notNullOnly"
                        class="rounded border-stone-300 text-amber-600 focus:ring-amber-500 h-3.5 w-3.5"
                      />
                      <span class="text-[11px] font-medium text-stone-600"
                        >Any Non-Null</span
                      >
                    </label>
                  </div>

                  <!-- Multi-select (Disabled/Hidden if Not Null is checked) -->
                  <div v-if="!filter.notNullOnly">
                    <select
                      multiple
                      v-model="filter.values"
                      class="w-full text-xs border border-stone-300 rounded-md p-1.5 bg-white h-20 focus:ring-1 focus:ring-amber-500"
                    >
                      <option
                        v-for="val in filter.availableValues"
                        :key="val"
                        :value="val"
                      >
                        {{ val }}
                      </option>
                    </select>
                    <span class="text-[10px] text-stone-400 mt-0.5 block"
                      >Hold Ctrl/Cmd to select multiple.</span
                    >
                  </div>
                  <div
                    v-else
                    class="text-[11px] text-amber-700 bg-amber-50 border border-amber-200 rounded p-2 italic h-20 flex items-center justify-center"
                  >
                    Matching all non-empty rows for this column.
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
      <!-- Execution Button -->
      <div class="pt-2">
        <button
          type="submit"
          :disabled="loading"
          class="bg-emerald-700 hover:bg-emerald-800 text-white font-medium py-2.5 px-5 rounded-lg shadow-sm transition-colors disabled:opacity-50 flex items-center space-x-2"
        >
          <span>{{
            loading ? "Running..." : "Execute Consensus Pipeline"
          }}</span>
        </button>
      </div>
    </form>

    <div
      v-if="output"
      class="bg-stone-950 text-stone-200 rounded-xl p-4 font-mono text-xs shadow-md space-y-2"
    >
      <div
        class="flex justify-between items-center border-b border-stone-800 pb-2"
      >
        <span class="font-bold flex items-center space-x-2">
          <span
            :class="
              output.status === 'running'
                ? 'bg-amber-500 animate-pulse'
                : output.status === 'success'
                  ? 'bg-green-500'
                  : 'bg-red-500'
            "
            class="w-2.5 h-2.5 rounded-full inline-block"
          ></span>
          <span>Pipeline Execution Logs</span>
        </span>
        <span class="text-[10px] text-stone-500 uppercase tracking-wider">{{
          output.status
        }}</span>
      </div>
      <pre
        ref="logContainer"
        class="whitespace-pre-wrap h-40 overflow-y-auto text-stone-300 leading-relaxed"
        >{{ output.logs }}</pre
      >
    </div>

    <div
      v-if="output"
      class="bg-amber-50/60 border border-amber-200 rounded-xl p-5 space-y-5"
    >
      <div class="flex items-center justify-between">
        <div class="flex items-center space-x-3">
          <h3 class="text-sm font-bold text-amber-900 tracking-wide uppercase">
            Pipeline Execution Result
          </h3>

          <!-- Dynamic Status Pill -->
          <span
            :class="
              output.status === 'success'
                ? 'bg-green-100 text-green-800 border-green-300'
                : output.status === 'running'
                  ? 'bg-amber-100 text-amber-800 border-amber-300 animate-pulse'
                  : 'bg-red-100 text-red-800 border-red-300'
            "
            class="px-2.5 py-0.5 text-xs font-semibold rounded-full border uppercase tracking-wider transition-colors duration-300"
          >
            {{
              output.status === "running"
                ? "Running..."
                : output.status === "success"
                  ? "Success"
                  : "Failure"
            }}
          </span>
        </div>

        <!-- Download button (Only shows if successful and download URL exists) -->
        <a
          v-if="output.download_url && output.status === 'success'"
          v-bind:href="downloaded ? null : output.download_url"
          @click="handleDownload"
          :class="
            downloaded
              ? 'bg-stone-200 text-stone-400 cursor-not-allowed pointer-events-none border-stone-300'
              : 'bg-amber-600 hover:bg-amber-700 text-white cursor-pointer shadow-xs'
          "
          class="inline-flex items-center space-x-1.5 text-xs font-medium px-3.5 py-2 rounded-lg transition-colors border border-transparent"
        >
          <svg
            class="w-4 h-4"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4"
            />
          </svg>
          <span>{{
            downloaded ? "Bundle Downloaded" : "Download (.zip)"
          }}</span>
        </a>
      </div>

      <div
        class="bg-white border border-stone-200 rounded-lg p-4 shadow-sm space-y-4"
      >
        <div
          class="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 border-b border-stone-100 pb-3"
        >
          <h4
            class="text-xs font-semibold text-stone-700 uppercase tracking-wider"
          >
            Visualizations
          </h4>

          <!-- Tab Navigation Buttons -->
          <div
            v-if="output.graphs && output.graphs.length > 0"
            class="flex flex-wrap gap-1 bg-stone-100 p-1 rounded-lg"
          >
            <button
              v-for="(graph, index) in output.graphs"
              :key="index"
              @click="activeGraphTab = index"
              :class="
                activeGraphTab === index
                  ? 'bg-white text-stone-900 shadow-sm font-semibold'
                  : 'text-stone-600 hover:text-stone-900'
              "
              class="px-3 py-1 text-xs rounded-md transition-all"
            >
              {{ graph.title || `Chart ${index + 1}` }}
            </button>
          </div>
        </div>

        <!-- Chart Container -->
        <div
          class="w-full h-[600px] bg-stone-50 rounded border border-stone-200 p-2"
        >
          <PlotlyChart
            v-if="
              output.graphs &&
              output.graphs.length > 0 &&
              output.graphs[activeGraphTab]
            "
            :key="activeGraphTab"
            :data="output.graphs[activeGraphTab].data"
            :layout="output.graphs[activeGraphTab].layout"
          />
          <span
            v-else
            class="text-stone-400 text-xs flex items-center justify-center h-full"
          >
            No graph data available
          </span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { apiFetch } from "@/utils/api";
import { ref } from "vue";
import PlotlyChart from "@/components/PlotlyChart.vue";
import Papa from "papaparse";
const loading = ref(false);
const output = ref(null);
// output.value = { logs: "" };
const activeGraphTab = ref(0);
const downloaded = ref(false);
const requiredColumns = ["DArT Sample ID", "Reference"];

// Triggered when the user clicks the download link
const handleDownload = () => {
  setTimeout(() => {
    downloaded.value = true;
  }, 200);
};

const form = ref({
  cropName: "Wheat",
  minClusterSize: 3,
  metadataFile: null,
  countsFile: null,
  genotypeFile: null,

  showAdvanced: false,
  pcaMarkerPercentage: 90,
  availableColumns: [],
  filters: [], // <-- Array storing multiple filter rules: [{ column: '', values: [], availableValues: [] }]
  _parsedMetadataRows: [],
});

// Add a new empty filter rule row
const addFilter = () => {
  form.value.filters.push({
    column: "",
    values: [],
    availableValues: [],
    notNullOnly: false,
  });
};

// Remove a specific filter rule row
const removeFilter = (index) => {
  form.value.filters.splice(index, 1);
};

// Populate unique values when a column is selected inside a specific filter row
const onFilterColumnChange = (filterItem) => {
  const col = filterItem.column;
  if (!col || !form.value._parsedMetadataRows) {
    filterItem.availableValues = [];
    filterItem.values = [];
    return;
  }

  // Extract unique values for this column from the parsed metadata
  const uniqueVals = [
    ...new Set(form.value._parsedMetadataRows.map((r) => r[col])),
  ].filter(Boolean);
  filterItem.availableValues = uniqueVals;
  filterItem.values = []; // Reset selected values for this row
};

const handleMetadataUpload = (event) => {
  const file = event.target.files?.[0];
  if (!file) return;

  if (typeof fileError !== "undefined") {
    fileError.value = null;
  }

  const resetMetadataState = () => {
    form.value.metadataFile = null;
    form.value.availableColumns = [];
    form.value._parsedMetadataRows = [];
    form.value.filters = [];
    if (typeof availableColumns !== "undefined") {
      availableColumns.value = [];
    }
    if (form.value.selectedMetadataColumns !== undefined) {
      form.value.selectedMetadataColumns = [];
    }
    if (event.target) {
      event.target.value = "";
    }
  };

  // Use Papa Parse to robustly handle headers, quotes, and delimiters
  Papa.parse(file, {
    header: true, // Automatically maps columns to object keys using the header row
    skipEmptyLines: true, // Ignores blank lines
    dynamicTyping: false, // Keeps metadata as strings (crucial for exact category matching)
    transformHeader: (header) => header.trim(), // Trims whitespace from column titles
    complete: (results) => {
      const fields =
        results.meta.fields ||
        (results.data && results.data.length > 0
          ? Object.keys(results.data[0])
          : []);

      const missingColumns = (requiredColumns || []).filter(
        (reqCol) => !fields.includes(reqCol),
      );

      if (missingColumns.length > 0) {
        const message = `The uploaded CSV is missing required (case-sensitive) columns: ${missingColumns.join(", ")}.`;
        if (typeof fileError !== "undefined") {
          fileError.value = message;
        } else {
          alert(message);
        }
        resetMetadataState();
        return;
      }

      if (!results.data || results.data.length === 0) {
        const message = "The uploaded metadata file contains no data rows.";
        if (typeof fileError !== "undefined") {
          fileError.value = message;
        } else {
          alert(message);
        }
        resetMetadataState();
        return;
      }

      // Validation passed: save file and parsed metadata
      form.value.metadataFile = file;
      form.value.availableColumns = fields;
      form.value._parsedMetadataRows = results.data;
      form.value.filters = [];

      if (typeof availableColumns !== "undefined") {
        availableColumns.value = fields.filter(
          (col) => !(requiredColumns || []).includes(col),
        );
      }
      if (form.value.selectedMetadataColumns !== undefined) {
        form.value.selectedMetadataColumns = [...(requiredColumns || [])];
      }
    },
    error: (error) => {
      console.error("Failed to parse metadata file:", error);
      const message =
        "Failed to parse CSV/TSV file. Please check file formatting.";
      if (typeof fileError !== "undefined") {
        fileError.value = message;
      } else {
        alert(message);
      }
      resetMetadataState();
    },
  });
};

// Triggered when user selects a metadata column
const onColumnChange = () => {
  const col = form.value.selectedMetadataColumn;
  if (!col || !form.value._parsedMetadataRows) {
    form.value.availableValues = [];
    form.value.selectedMetadataValues = [];
    return;
  }

  // Extract unique values for this column
  const uniqueVals = [
    ...new Set(form.value._parsedMetadataRows.map((r) => r[col])),
  ].filter(Boolean);
  form.value.availableValues = uniqueVals;
  form.value.selectedMetadataValues = []; // Reset selection
};

// Capture the target file when it drops into the DOM input node
function handleFileUpload(event, fileKey) {
  const file = event.target.files[0];
  if (file) {
    if (fileKey === "metadata") {
      fileError.value = null;

      Papa.parse(file, {
        header: true,
        preview: 1,
        complete: (results) => {
          const fields = results.meta.fields || [];
          const missingColumns = requiredColumns.filter(
            (reqCol) => !fields.includes(reqCol),
          );

          if (missingColumns.length > 0) {
            fileError.value = `The uploaded CSV is missing required columns.`;
            form.value.metadataFile = null;
            availableColumns.value = [];
            form.value.selectedMetadataColumns = [];
            event.target.value = "";
            return;
          }

          form.value.metadataFile = file;
        },
        error: (error) => {
          fileError.value =
            "Failed to parse CSV file. Please check the format.";
          console.error("Papa Parse error:", error);
        },
      });
    }
    if (fileKey === "counts") form.value.countsFile = file;
    if (fileKey === "genotype") form.value.genotypeFile = file;
  }
}

async function runConsensusPipeline() {
  downloaded.value = false; // Reset state for the new run
  output.value = { logs: "" };

  // Guard clause to ensure files exist before triggering upload pipeline
  if (
    !form.value.metadataFile ||
    !form.value.countsFile ||
    !form.value.genotypeFile
  ) {
    alert("Please upload all three DArT files before running the pipeline.");
    return;
  }

  loading.value = true;

  // Initialize output state so logs start empty and status shows running
  output.value = {
    status: "running",
    logs: "",
    graph: null,
    download_url: null,
    parameters_used: null,
  };

  try {
    const formData = new FormData();
    formData.append("crop_name", form.value.cropName);
    formData.append("min_cluster_size", form.value.minClusterSize || 3);
    formData.append("metadata_file", form.value.metadataFile);
    formData.append("counts_file", form.value.countsFile);
    formData.append("genotype_file", form.value.genotypeFile);
    formData.append("pca_marker_percentage", form.value.pcaMarkerPercentage);

    // Serialize the array of filter rules to JSON
    const serializedFilters = form.value.filters
      .filter((f) => f.column && (f.values.length > 0 || f.notNullOnly))
      .map((f) => ({
        column: f.column,
        notNullOnly: f.notNullOnly || false,
        values: f.notNullOnly ? [] : f.values,
      }));

    formData.append("metadata_filters", JSON.stringify(serializedFilters));

    const response = await apiFetch("/api/consensus", {
      method: "POST",
      body: formData,
    });

    if (!response.ok)
      throw new Error("Server error during pipeline execution.");

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = ""; // <-- BUFFER TO CATCH PARTIAL CHUNKS

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      // Append incoming chunk to the buffer
      buffer += decoder.decode(value, { stream: true });

      // Split by newline
      const lines = buffer.split("\n");

      // Keep the last element in the buffer if it's an incomplete line;
      // process all preceding fully-formed lines.
      buffer = lines.pop();

      for (const line of lines) {
        if (!line.trim()) continue;

        try {
          const packet = JSON.parse(line);

          if (packet.type === "log") {
            output.value.logs += `${packet.message}\n`;
          } else if (packet.type === "result") {
            output.value.status = packet.status;
            output.value.graphs = packet.graphs;
            output.value.download_url = packet.download_url;
            output.value.parameters_used = packet.parameters_used;
            console.log(packet.graphs);
          }
        } catch (parseError) {
          console.error("Skipping malformed line:", line, parseError);
        }
      }
    }
  } catch (err) {
    console.error(err);
    output.value.status = "failure";
    output.value.logs += `\n[ERROR] Failed to execute pipeline backend script: ${err.message}`;
  } finally {
    loading.value = false;
  }
}
</script>
