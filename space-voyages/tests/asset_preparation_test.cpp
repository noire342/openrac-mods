// SPDX-License-Identifier: GPL-3.0-or-later
#include "asset_preparation.hpp"
#include <chrono>
#include <cstdio>
#include <fstream>
#include <iostream>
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
struct CurrentDirectory {
    fs::path previous=fs::current_path();
    explicit CurrentDirectory(const fs::path& path){fs::current_path(path);}
    ~CurrentDirectory(){std::error_code error;fs::current_path(previous,error);}
};
template<class F> void refuses(F fn){bool caught=false;try{fn();}catch(const std::runtime_error&){caught=true;}check(caught);}
}
int main(int argc,char** argv){
    try{
        if(argc>1&&std::string(argv[1])=="--echo-arguments"){
            for(const auto& arg:spacevoyages::process_arguments())std::cout<<arg<<'\n';
            return 0;
        }
        using namespace spacevoyages;
        Fixture fixture;
        AssetPreparationRequest request;request.region="pal";request.cache_root=fixture.root/"cache";
        request.game_data=fixture.root/"own game data";fs::create_directory(request.game_data);
        request.helper=fixture.root/"extractor.exe";write(request.helper,"synthetic executable stand-in");
        request.exported_levels=fixture.root/"levels";
        int calls=0;
        const AssetPreparationValidator valid=[](const fs::path& path,bool){
            std::ifstream input(path/"space_sky.rgba.bin",std::ios::binary);
            return std::string((std::istreambuf_iterator<char>(input)),{})=="synthetic-test";
        };
        const auto run=[&](const fs::path& helper,const std::vector<std::string>& args,const fs::path& log){
            ++calls;check(helper==request.helper&&log.parent_path()==request.cache_root);
            std::vector<std::string> command{"extractor"};command.insert(command.end(),args.begin(),args.end());
            check(command_line_path(command,"--data")==request.game_data);
            check(command_line_path(command,"--levels")==request.exported_levels);
            pack(command_line_path(command,"--out"));return 0;
        };
        const auto first=prepare_assets(request,run,valid);check(calls==1&&fs::exists(first/"cache-ready.txt"));
        check(prepare_assets(request,{},valid)==first); // A ready cache needs no helper or original I/O.
        request.bundled_assets=fixture.root/"assets";
        auto migrated=request.bundled_assets/"native-assets-v1-pal-retry-1";
        pack(migrated);
        check(prepare_assets(request,{},valid)==migrated);
        write(migrated/"space_sky.rgba.bin","broken");
        check(prepare_assets(request,{},valid)==first&&calls==1);
        request.bundled_assets.clear();
        request.configured_assets=fixture.root/"explicit";pack(request.configured_assets);
        check(prepare_assets(request,{},valid)==request.configured_assets);
        request.configured_assets=fixture.root/"wrong-explicit";
        refuses([&]{prepare_assets(request,run,valid);});check(calls==1);
        request.configured_assets.clear();
        request.bundled_assets=fixture.root/"private-local-pack";pack(request.bundled_assets);
        check(prepare_assets(request,{},valid)==request.bundled_assets);request.bundled_assets.clear();
        // A wrong-region or incomplete cache is retained, and a fresh sibling is built.
        write(first/"cache-ready.txt","SVASSET1\nntsc\n");
        const auto retry=prepare_assets(request,run,valid);check(calls==2&&retry!=first&&fs::exists(first));
        check(prepare_assets(request,{},valid)==retry);
        write(retry/"cache-ready.txt","SVASSET1\npal\nextra");
        refuses([&]{prepare_assets(request,[](const auto&,const auto&,const auto&){return 9;},valid);});
        check(fs::exists(first)&&fs::exists(retry));
        // An intact marker cannot hide corrupt payloads; keep that directory and
        // make the next extraction in a fresh sibling.
        write(retry/"cache-ready.txt","SVASSET1\npal\n");
        write(retry/"space_sky.rgba.bin","corrupt");
        const auto repaired=prepare_assets(request,run,valid);
        check(calls==3&&repaired!=retry&&fs::exists(retry/"space_sky.rgba.bin"));
        // Explicit overrides also pass the consumer's full format validator.
        request.configured_assets=retry;refuses([&]{prepare_assets(request,run,valid);});
        request.configured_assets.clear();
        // Every argument is resolved against the host CWD, not the helper CWD.
        {
        // CI workspaces and TEMP can be on different Windows drives. Exercise
        // real relative inputs from a CWD where they are representable.
        CurrentDirectory scoped_directory(fixture.parent);
        auto relative=request;relative.cache_root=fs::relative(fixture.root/"relative-cache");
        relative.game_data=fs::relative(request.game_data);relative.exported_levels=fs::relative(request.exported_levels);
        relative.helper=fs::relative(request.helper);
        const auto relative_result=prepare_assets(relative,[&](const fs::path& helper,const std::vector<std::string>& args,const fs::path& log){
            check(helper==request.helper&&log.is_absolute());
            std::vector<std::string> command{"extractor"};command.insert(command.end(),args.begin(),args.end());
            check(command_line_path(command,"--data")==request.game_data);
            check(command_line_path(command,"--levels")==request.exported_levels);
            const auto output=command_line_path(command,"--out");check(output.is_absolute());pack(output);return 0;
        },valid);
        check(relative_result.is_absolute());
        }
        request.region="pal1";refuses([&]{prepare_assets(request,run,valid);});request.region="pal";
        write(repaired/"cache-ready.txt","invalid");
        request.game_data.clear();refuses([&]{prepare_assets(request,run,valid);});
        request.game_data=fixture.root/"own game data";request.helper.clear();refuses([&]{prepare_assets(request,run,valid);});
        check(command_line_path({"app","--data=one","--data","two words"},"--data")==fs::path("two words"));
        check(command_line_path({"app","--data","--levels","levels"},"--data").empty());
        check(quote_process_argument(L"")==L"\"\"");
        check(quote_process_argument(L"path\\")==L"\"path\\\\\"");
#ifdef _WIN32
        const std::string literal=u8"literal $(not-a-shell) & | \u00e8 \\\"tail\\";
        const auto log=fixture.root/"child.log";
        check(run_asset_preparation(fs::absolute(argv[0]),{"--echo-arguments",literal},log)==0);
        std::ifstream input(log,std::ios::binary);const std::string captured((std::istreambuf_iterator<char>(input)),{});
        check(captured.find(literal)!=std::string::npos);
#endif
        std::puts("PASS: explicit/local/atomic cached resources, source preservation, regions, retry, Unicode and shell-free contained child arguments");
        return 0;
    }catch(const std::exception& error){std::fprintf(stderr,"%s\n",error.what());return 1;}
}
