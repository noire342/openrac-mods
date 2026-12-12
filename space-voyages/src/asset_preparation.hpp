// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <filesystem>
#include <functional>
#include <string>
#include <vector>

namespace spacevoyages {

// Paths are supplied by the host adapter. Preparation knows neither SDK tables
// nor campaign state, and can write only its own new cache directories.
struct AssetPreparationRequest {
    std::filesystem::path configured_assets;
    std::filesystem::path bundled_assets;
    std::filesystem::path cache_root;
    std::filesystem::path game_data;
    std::filesystem::path exported_levels;
    std::filesystem::path helper;
    std::string region;
};

using AssetPreparationRunner = std::function<int(
    const std::filesystem::path&, const std::vector<std::string>&,
    const std::filesystem::path&)>;
// The consumer validates the complete payload, not just its ready marker. The
// second argument identifies an automatically generated cache (which must also
// pass its checksum inventory), as opposed to a developer-supplied local pack.
using AssetPreparationValidator = std::function<bool(const std::filesystem::path&, bool generated_cache)>;

// Returns an existing pack or runs the bundled extractor once. A successful
// helper atomically publishes a pack and the region-specific ready marker.
// Corrupt/incomplete cache directories are retained; they are never deleted.
std::filesystem::path prepare_assets(const AssetPreparationRequest&, const AssetPreparationRunner&,
                                    const AssetPreparationValidator&);

// These are a compatibility fallback for clients predating SDK game_data_dir.
// No shell command is parsed or executed. Both --name value and --name=value
// are accepted, with the same last-value-wins rule as the native command line.
std::filesystem::path command_line_path(const std::vector<std::string>&, const std::string& option);
std::vector<std::string> process_arguments();
int run_asset_preparation(const std::filesystem::path&, const std::vector<std::string>&,
                          const std::filesystem::path& log);

// Windows argument quoting is independently testable, including Unicode paths,
// embedded quotes and final backslashes. It is not shell escaping.
std::wstring quote_process_argument(const std::wstring&);
}
