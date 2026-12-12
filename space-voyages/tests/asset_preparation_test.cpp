// SPDX-License-Identifier: GPL-3.0-or-later
#include "asset_preparation.hpp"
#include <chrono>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <stdexcept>

namespace {
namespace fs=std::filesystem;
void check(bool value){if(!value)throw std::runtime_error("asset preparation check failed");}
void write(const fs::path& path,const std::string& value){fs::create_directories(path.parent_path());std::ofstream(path,std::ios::binary)<<value;}
void pack(const fs::path& path,const std::string& region="pal"){
    write(path/"assets.tsv","synthetic-test");write(path/"font.tsv","synthetic-test");
    write(path/"space_sky.rgba.bin","synthetic-test");
    write(path/"cache-ready.txt","SVASSET1\n"+region+"\n");
}
struct Fixture {
    fs::path parent=fs::absolute(fs::temp_directory_path());
    fs::path root=parent/("space-asset-preparation-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    Fixture(){check(fs::create_directory(root));}
    ~Fixture(){
        // Only the fresh named fixture is eligible for recursive cleanup.
        if(root.parent_path()==parent&&root.filename().string().rfind("space-asset-preparation-",0)==0){
            std::error_code error;fs::remove_all(root,error);
        }
    }
};
template<class F> void refuses(F fn){bool caught=false;try{fn();}catch(const std::runtime_error&){caught=true;}check(caught);}
}
int main(){
    try{
        using namespace spacevoyages;
        Fixture fixture;
        AssetPreparationRequest request;
        request.region="pal";
        request.cache_root=fixture.root/"mod-data";
        request.bundled_assets=fixture.root/"installed plugin"/"assets";
        const auto local=request.bundled_assets/"native-assets-v1-pal";
        const auto previous=request.cache_root/"native-assets-v1-pal";
        bool generated=false;
        const AssetPreparationValidator valid=[&](const fs::path& path,bool is_cache){
            generated=is_cache;
            std::ifstream input(path/"space_sky.rgba.bin",std::ios::binary);
            return std::string((std::istreambuf_iterator<char>(input)),{})=="synthetic-test";
        };
        // A missing installation cannot create files or launch a tool, even
        // when a legacy executable happens to remain in the plugin directory.
        write(request.bundled_assets.parent_path()/"tools/windows-x86_64/space-voyages-assets.exe","old fixture");
        refuses([&]{find_assets(request,valid);});
        check(!fs::exists(request.cache_root)&&!fs::exists(request.bundled_assets));
        pack(previous);
        check(find_assets(request,valid)==previous&&generated);
        pack(local);
        check(find_assets(request,valid)==local&&generated);
        write(local/"cache-ready.txt","SVASSET1\nntsc\n");
        check(find_assets(request,valid)==previous);
        write(local/"cache-ready.txt","SVASSET1\npal\nextra");
        check(find_assets(request,valid)==previous);
        pack(local);
        write(local/"space_sky.rgba.bin","corrupt");
        check(find_assets(request,valid)==previous);
        const auto retry=request.bundled_assets/"native-assets-v1-pal-retry-2";
        pack(retry);
        check(find_assets(request,valid)==retry&&fs::exists(local));
        request.cache_root.clear();
        check(find_assets(request,valid)==retry);
        request.configured_assets=local;
        refuses([&]{find_assets(request,valid);});
        request.configured_assets=fixture.root/"override";pack(request.configured_assets);
        check(find_assets(request,valid)==request.configured_assets&&!generated);
        request.configured_assets.clear();
        request.region="pal1";refuses([&]{find_assets(request,valid);});
        request.region="ntsc";refuses([&]{find_assets(request,valid);});
        request.region="pal";
        pack(request.bundled_assets);
        check(find_assets(request,valid)==request.bundled_assets&&!generated);
        refuses([&]{find_assets(request,{});});
        std::puts("PASS: read-only local and legacy caches, region, inventory callback and retries");
        return 0;
    }catch(const std::exception& error){std::fprintf(stderr,"%s\n",error.what());return 1;}
}
