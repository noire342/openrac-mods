// SPDX-License-Identifier: GPL-3.0-or-later
#include "asset_preparation.hpp"
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <chrono>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <shellapi.h>
#endif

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
#ifdef _WIN32
std::string utf8(const wchar_t* text) {
    const int size=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,text,-1,nullptr,0,nullptr,nullptr);
    if(size<1)throw std::runtime_error("Invalid Unicode process argument");
    std::string value(std::size_t(size),'\0');
    if(!WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,text,-1,value.data(),size,nullptr,nullptr))
        throw std::runtime_error("Cannot read process arguments");
    value.pop_back();return value;
}
struct Handle {
    HANDLE value=INVALID_HANDLE_VALUE;
    Handle()=default;
    explicit Handle(HANDLE handle):value(handle){}
    Handle(const Handle&)=delete;
    Handle& operator=(const Handle&)=delete;
    ~Handle(){if(value&&value!=INVALID_HANDLE_VALUE)CloseHandle(value);}
    explicit operator bool()const{return value&&value!=INVALID_HANDLE_VALUE;}
};
#endif
}

std::filesystem::path prepare_assets(const AssetPreparationRequest& supplied,const AssetPreparationRunner& run,
                                    const AssetPreparationValidator& validate) {
    if(!validate)throw std::runtime_error("Scene resource validation is unavailable");
    auto request=supplied;
    // The extractor runs beside its executable. Resolve host-relative command
    // line paths before changing that working directory in the child process.
    for(auto* path:{&request.configured_assets,&request.bundled_assets,&request.cache_root,
                    &request.game_data,&request.exported_levels,&request.helper})
        if(!path->empty())*path=std::filesystem::absolute(*path).lexically_normal();
    if(!request.configured_assets.empty()){
        if(!pack_present(request.configured_assets)||!validate(request.configured_assets,false))
            throw std::runtime_error("Configured scene resources are missing or incomplete");
        return request.configured_assets;
    }
    if(pack_present(request.bundled_assets)&&validate(request.bundled_assets,false))return request.bundled_assets;
    if(request.region!="pal"&&request.region!="ntsc")
        throw std::runtime_error("Automatic scene preparation supports R&C1 PAL v2.00 and NTSC-U only");
    if(request.cache_root.empty())throw std::runtime_error("OpenRAC did not provide a writable mod data directory");
    const auto base="native-assets-v1-"+request.region;
    // preview.5 wrote its scene cache under the plugin. Validate it just
    // like an automatically built cache before opening the disc again.
    if(!request.bundled_assets.empty()){
        for(unsigned attempt=0;attempt<16;++attempt){
            const auto candidate=request.bundled_assets/(base+(attempt?"-retry-"+std::to_string(attempt):""));
            if(cache_ready(candidate,request.region)&&validate(candidate,true))return candidate;
        }
    }
    std::filesystem::path output;
    for(unsigned attempt=0;attempt<16;++attempt){
        const auto candidate=request.cache_root/(base+(attempt?"-retry-"+std::to_string(attempt):""));
        if(cache_ready(candidate,request.region)&&validate(candidate,true))return candidate;
        if(output.empty()&&!std::filesystem::exists(candidate))output=candidate;
    }
    if(output.empty())throw std::runtime_error("Scene resource cache needs maintenance; all preparation slots are occupied");
    if(request.game_data.empty()||!std::filesystem::exists(request.game_data))
        throw std::runtime_error("Original R&C1 data is unavailable. Import your own disc into OpenRAC before enabling Space Voyages");
    if(!run||!std::filesystem::is_regular_file(request.helper))
        throw std::runtime_error("The bundled scene extractor is missing. Reinstall the complete Space Voyages package");
    std::filesystem::create_directories(request.cache_root);
    std::vector<std::string> arguments{"--data",request.game_data.u8string(),"--region",request.region,"--out",output.u8string()};
    if(!request.exported_levels.empty()){
        arguments.emplace_back("--levels");arguments.push_back(request.exported_levels.u8string());
    }
    const auto log=request.cache_root/("prepare-"+request.region+".log");
    const int code=run(request.helper,arguments,log);
    // Another launch may have published the same cache while this helper ran.
    if(cache_ready(output,request.region)&&validate(output,true))return output;
    throw std::runtime_error("Scene resource preparation did not complete (code "+std::to_string(code)+
        "). Details: "+log.u8string());
}

std::filesystem::path command_line_path(const std::vector<std::string>& arguments,const std::string& option) {
    std::filesystem::path value;
    for(std::size_t i=1;i<arguments.size();++i){
        if(arguments[i]==option){
            if(i+1<arguments.size()&&arguments[i+1].rfind("--",0)!=0)value=std::filesystem::u8path(arguments[++i]);
        }else if(arguments[i].rfind(option+"=",0)==0)value=std::filesystem::u8path(arguments[i].substr(option.size()+1));
    }
    return value;
}

std::wstring quote_process_argument(const std::wstring& argument) {
    std::wstring result=L"\"";std::size_t slashes=0;
    for(wchar_t character:argument){
        if(character==L'\\'){++slashes;continue;}
        if(character==L'\"'){result.append(slashes*2+1,L'\\');result+=character;}
        else {result.append(slashes,L'\\');result+=character;}
        slashes=0;
    }
    result.append(slashes*2,L'\\');result+=L'\"';return result;
}

std::vector<std::string> process_arguments() {
#ifdef _WIN32
    int count{};auto* argv=CommandLineToArgvW(GetCommandLineW(),&count);
    if(!argv)throw std::runtime_error("Cannot read the OpenRAC command line");
    struct Release {wchar_t** argv;~Release(){LocalFree(argv);}} release{argv};
    std::vector<std::string> result;result.reserve(std::size_t(count));
    for(int i=0;i<count;++i)result.push_back(utf8(argv[i]));
    return result;
#else
    return {};
#endif
}

int run_asset_preparation(const std::filesystem::path& executable,const std::vector<std::string>& arguments,
                          const std::filesystem::path& log) {
#ifdef _WIN32
    SECURITY_ATTRIBUTES security{sizeof security,nullptr,TRUE};
    Handle output(CreateFileW(log.c_str(),GENERIC_WRITE,FILE_SHARE_READ|FILE_SHARE_WRITE,&security,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr));
    Handle input(CreateFileW(L"NUL",GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE,&security,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr));
    if(!output||!input)throw std::runtime_error("Cannot open the local scene preparation log");
    SIZE_T size{};InitializeProcThreadAttributeList(nullptr,1,0,&size);
    std::vector<unsigned char> storage(size);
    auto* attributes=reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(storage.data());
    if(!InitializeProcThreadAttributeList(attributes,1,0,&size))throw std::runtime_error("Cannot prepare extractor process attributes");
    struct ReleaseAttributes {LPPROC_THREAD_ATTRIBUTE_LIST value;~ReleaseAttributes(){DeleteProcThreadAttributeList(value);}} release{attributes};
    HANDLE inherited[]{output.value,input.value};
    if(!UpdateProcThreadAttribute(attributes,0,PROC_THREAD_ATTRIBUTE_HANDLE_LIST,inherited,sizeof inherited,nullptr,nullptr))
        throw std::runtime_error("Cannot restrict extractor handles");
    STARTUPINFOEXW startup{};startup.StartupInfo.cb=sizeof startup;
    startup.StartupInfo.dwFlags=STARTF_USESTDHANDLES;startup.StartupInfo.hStdOutput=output.value;
    startup.StartupInfo.hStdError=output.value;startup.StartupInfo.hStdInput=input.value;startup.lpAttributeList=attributes;
    Handle job(CreateJobObjectW(nullptr,nullptr));
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};limits.BasicLimitInformation.LimitFlags=JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    if(!job||!SetInformationJobObject(job.value,JobObjectExtendedLimitInformation,&limits,sizeof limits))
        throw std::runtime_error("Cannot contain the scene preparation process");
    auto command=quote_process_argument(executable.wstring());
    for(const auto& argument:arguments)command+=L" "+quote_process_argument(std::filesystem::u8path(argument).wstring());
    PROCESS_INFORMATION process{};
    if(!CreateProcessW(executable.c_str(),command.data(),nullptr,nullptr,TRUE,
        CREATE_NO_WINDOW|CREATE_SUSPENDED|EXTENDED_STARTUPINFO_PRESENT,nullptr,executable.parent_path().c_str(),
        &startup.StartupInfo,&process))throw std::runtime_error("Cannot start the bundled scene extractor");
    Handle child(process.hProcess),thread(process.hThread);
    if(!AssignProcessToJobObject(job.value,child.value)){
        TerminateProcess(child.value,1);throw std::runtime_error("Cannot contain the scene extractor child process");
    }
    if(ResumeThread(thread.value)==DWORD(-1))throw std::runtime_error("Cannot resume the scene extractor");
    const DWORD waited=WaitForSingleObject(child.value,15*60*1000);
    if(waited!=WAIT_OBJECT_0)throw std::runtime_error("Scene preparation did not finish within fifteen minutes");
    DWORD code{};if(!GetExitCodeProcess(child.value,&code))throw std::runtime_error("Cannot read the scene preparation result");
    return code>0x7fffffffu?1:int(code);
#else
    (void)executable;(void)arguments;(void)log;
    throw std::runtime_error("Automatic preparation is currently provided for Windows x64; use tools/prepare_assets.py on other hosts");
#endif
}
}
