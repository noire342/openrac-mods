// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include "official_audio.hpp"
#include <filesystem>

namespace spacevoyages {
struct OfficialAssets {
    std::filesystem::path plugin_root;
    std::string prefix;
    std::array<OfficialAudioFile,scene_audio_clip_count> audio;
    OfficialMusicSource music;
};

// The SDK resolves prop and sound paths inside the installed mod directory.
// Keep this derived cache separate from the canonical preparation directory.
OfficialAssets prepare_official_assets(const std::filesystem::path& canonical,
    const std::filesystem::path& plugin_root,const std::filesystem::path& cache_root,
    const std::filesystem::path& helper,const std::string& region);
}
