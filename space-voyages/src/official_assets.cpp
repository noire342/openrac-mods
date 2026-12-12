// SPDX-License-Identifier: GPL-3.0-or-later
#include "official_assets.hpp"
#include "asset_inventory.hpp"
#include "asset_preparation.hpp"
#include <algorithm>
#include <fstream>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string_view>

namespace spacevoyages {
namespace {
namespace fs=std::filesystem;
constexpr std::array<std::string_view,scene_audio_clip_count> roles{
    "music","engine_531","engine_532","engine_533","laser_532","laser_533",
    "rock_hit","rock_destroyed","ship_hit","ship_destroyed","respawn",
    "turbo_531","turbo_532","turbo_533"};

bool valid_wave_path(const std::string& name){
    if(name.empty()||name.find_first_of("\\:")!=std::string::npos)return false;
    const auto path=fs::u8path(name);
    if(path.is_absolute()||path.extension()!=".wav")return false;
    return std::none_of(path.begin(),path.end(),[](const auto& part){return part==".."||part==".";});
}

std::optional<OfficialAssets> read_native_pack(const fs::path& plugin,const fs::path& output,
                                              const std::string& region){
    const auto expected="SVSDK42ASSET1\n"+region+"\n";
    std::ifstream marker(output/"native-ready.txt",std::ios::binary);
    std::string bytes(expected.size()+1,'\0');
    marker.read(bytes.data(),static_cast<std::streamsize>(bytes.size()));
    if(marker.gcount()!=static_cast<std::streamsize>(expected.size())||
       bytes.compare(0,expected.size(),expected)!=0||
       !verify_asset_inventory(output,AssetInventoryKind::NativeSdk42))return std::nullopt;

    OfficialAssets result;
    result.plugin_root=plugin;
    result.prefix=output.lexically_relative(plugin).generic_u8string();
    std::ifstream manifest(output/"native-assets.tsv");
    bool format=false;
    std::array<bool,scene_audio_clip_count> seen{};
    std::size_t rows=0;
    for(std::string line;std::getline(manifest,line);){
        if(++rows>2048||line.size()>8192)return std::nullopt;
        std::istringstream row(line);
        std::string kind;
        if(!(row>>kind)||kind.front()=='#')continue;
        if(!format){
            int version{};
            if(kind!="format"||!(row>>version)||version!=1)return std::nullopt;
            format=true;
            continue;
        }
        if(kind=="music-source"){
            if(result.music.intro_sector||!(row>>result.music.intro_sector>>result.music.loop_sector)||
               !result.music.intro_sector||result.music.loop_sector<=result.music.intro_sector||
               result.music.loop_sector>=0x400000)return std::nullopt;
            continue;
        }
        if(kind!="clip")continue;
        std::string role,full,intro,loop;
        unsigned rate{},channels{};
        std::uint64_t frames{},begin{},end{};
        if(!(row>>role>>full>>rate>>channels>>frames>>begin>>end>>intro>>loop)||
           !valid_wave_path(full)||rate<8000||rate>96000||(channels!=1&&channels!=2)||
           !frames||frames>std::uint64_t(rate)*600||begin>frames||end>frames||
           (begin&&begin>=end))return std::nullopt;
        const auto found=std::find(roles.begin(),roles.end(),role);
        if(found==roles.end())return std::nullopt;
        const auto index=static_cast<std::size_t>(found-roles.begin());
        if(seen[index]||!fs::is_regular_file(output/fs::u8path(full)))return std::nullopt;
        seen[index]=true;
        auto& clip=result.audio[index];
        clip.path=result.prefix+'/'+full;
        if(loop!="-"){
            if(!valid_wave_path(loop)||!fs::is_regular_file(output/fs::u8path(loop)))return std::nullopt;
            clip.loop_path=result.prefix+'/'+loop;
        }
        if(intro!="-"){
            if(!begin||clip.loop_path.empty()||!valid_wave_path(intro)||
               !fs::is_regular_file(output/fs::u8path(intro)))return std::nullopt;
            clip.path=result.prefix+'/'+intro;
        }
    }
    if(!manifest.eof()||!format||!result.music.intro_sector)return std::nullopt;
    for(std::size_t i=0;i<seen.size();++i)
        if(i!=static_cast<std::size_t>(SceneAudioClipId::Respawn)&&!seen[i])return std::nullopt;
    return result;
}
}

OfficialAssets prepare_official_assets(const fs::path& canonical,const fs::path& plugin_root,
    const fs::path& cache_root,const fs::path& helper,const std::string& region){
    const auto plugin=fs::absolute(plugin_root).lexically_normal();
    const auto directory=plugin/"assets";
    const auto base="native-sdk42-v1-"+region;
    fs::path output;
    for(unsigned attempt=0;attempt<16;++attempt){
        const auto candidate=directory/(base+(attempt?"-retry-"+std::to_string(attempt):""));
        if(auto ready=read_native_pack(plugin,candidate,region))return std::move(*ready);
        if(output.empty()&&!fs::exists(candidate))output=candidate;
    }
    if(output.empty())throw std::runtime_error("No free slot for the local native-renderer cache");
    if(cache_root.empty()||!fs::is_regular_file(helper))
        throw std::runtime_error("Reinstall the complete Space Voyages ZIP to prepare native resources");
    fs::create_directories(directory);
    fs::create_directories(cache_root);
    const auto log=fs::absolute(cache_root)/"prepare-native.log";
    const int code=run_asset_preparation(fs::absolute(helper),{
        "--native-from",fs::absolute(canonical).u8string(),"--region",region,"--out",output.u8string()},log);
    if(auto ready=read_native_pack(plugin,output,region))return std::move(*ready);
    throw std::runtime_error("Native scene resource preparation failed (code "+std::to_string(code)+
                             "). Details: "+log.u8string());
}
}
