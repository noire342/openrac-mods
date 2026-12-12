// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <filesystem>
#include <functional>
#include <string>

namespace spacevoyages {

// Asset preparation is an explicit, offline setup step. The game only reads
// verified caches and never starts a helper or searches the player's disc.
struct AssetPreparationRequest {
    std::filesystem::path configured_assets;
    std::filesystem::path bundled_assets;
    std::filesystem::path cache_root;
    std::string region;
};

using AssetPreparationValidator = std::function<bool(const std::filesystem::path&, bool generated_cache)>;
std::filesystem::path find_assets(const AssetPreparationRequest&, const AssetPreparationValidator&);
}
