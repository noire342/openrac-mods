// SPDX-License-Identifier: GPL-3.0-or-later
#include "asset_preparation.hpp"
#include <fstream>
#include <stdexcept>

namespace spacevoyages {
namespace {
bool pack_present(const std::filesystem::path& path) {
    return !path.empty() && std::filesystem::is_regular_file(path/"assets.tsv") &&
        std::filesystem::is_regular_file(path/"font.tsv") &&
        std::filesystem::is_regular_file(path/"space_sky.rgba.bin");
}
bool cache_ready(const std::filesystem::path& path,const std::string& region) {
    if(!pack_present(path))return false;
    std::ifstream input(path/"cache-ready.txt",std::ios::binary);
    const std::string expected="SVASSET1\n"+region+"\n";
    // A bounded read: an unrelated or malformed file cannot become a cache.
    std::string value(expected.size()+1,'\0');
    input.read(value.data(),std::streamsize(value.size()));
    return input.gcount()==std::streamsize(expected.size()) &&
        value.compare(0,expected.size(),expected)==0;
}
}

std::filesystem::path find_assets(const AssetPreparationRequest& supplied,
                                  const AssetPreparationValidator& validate) {
    if(!validate)throw std::runtime_error("Scene resource validation is unavailable");
    auto request=supplied;
    for(auto* path:{&request.configured_assets,&request.bundled_assets,&request.cache_root})
        if(!path->empty())*path=std::filesystem::absolute(*path).lexically_normal();
    if(!request.configured_assets.empty()){
        if(!pack_present(request.configured_assets)||!validate(request.configured_assets,false))
            throw std::runtime_error("Configured scene resources are missing or incomplete");
        return request.configured_assets;
    }
    if(pack_present(request.bundled_assets)&&validate(request.bundled_assets,false))return request.bundled_assets;
    if(request.region!="pal"&&request.region!="ntsc")
        throw std::runtime_error("Unsupported scene resource region");
    const auto base="native-assets-v1-"+request.region;
    // Prefer the offline setup output, then the mod-data cache from preview.4.
    for(const auto& root:{request.bundled_assets,request.cache_root}){
        if(root.empty())continue;
        for(unsigned attempt=0;attempt<16;++attempt){
            const auto candidate=root/(base+(attempt?"-retry-"+std::to_string(attempt):""));
            if(cache_ready(candidate,request.region)&&validate(candidate,true))return candidate;
        }
    }
    throw std::runtime_error("Missing or damaged scene cache. Close OpenRAC and run tools/prepare_local.py in the installed Space Voyages folder. See docs/QUICKSTART.md");
}
}
