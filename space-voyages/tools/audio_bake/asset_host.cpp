// SPDX-License-Identifier: GPL-3.0-or-later
// Fixed offline entry point. No Python CLI, user site, current directory or PYTHONPATH.
#include <Python.h>
#include <windows.h>
#include <filesystem>
#include <string>
#include <vector>

int bake_audio(int argc, char** argv);

namespace {
PyObject* render(PyObject*, PyObject* args) {
    auto count = PyTuple_Size(args);
    if(count != 4 && count != 8)
        return PyErr_Format(PyExc_ValueError, "Invalid audio argument count");
    std::vector<std::string> strings{"audio"};
    for(Py_ssize_t i=0;i<count;++i) {
        const auto* arg = PyUnicode_AsUTF8(PyTuple_GetItem(args,i));
        if(!arg) return nullptr;
        strings.emplace_back(arg);
    }
    std::vector<char*> argv;
    for(auto& s:strings) argv.push_back(s.data());
    if(bake_audio(static_cast<int>(argv.size()),argv.data()))
        return PyErr_Format(PyExc_ValueError, "Original audio offline render failed");
    Py_RETURN_NONE;
}
PyMethodDef methods[] = {{"render",render,METH_VARARGS,nullptr},{nullptr,nullptr,0,nullptr}};
PyModuleDef audio = {PyModuleDef_HEAD_INIT,"_space_audio",nullptr,-1,methods};
PyObject* init_audio(){return PyModule_Create(&audio);}
void check(PyStatus status) {
    if(PyStatus_Exception(status)) Py_ExitStatusException(status);
}
}

int wmain(int argc, wchar_t** argv) {
    wchar_t file[32768];
    const auto n = GetModuleFileNameW(nullptr, file, 32768);
    if(!n || n>=32768) return 1;
    const auto bin = std::filesystem::path(file).parent_path();
    if(PyImport_AppendInittab("_space_audio",init_audio)<0) return 1;
    PyPreConfig pre;
    PyPreConfig_InitIsolatedConfig(&pre);
    pre.utf8_mode = 1;
    check(Py_PreInitialize(&pre));
    PyConfig cfg;
    PyConfig_InitIsolatedConfig(&cfg);
    cfg.parse_argv = cfg.site_import = cfg.write_bytecode = 0;
    cfg.module_search_paths_set = 1;
    check(PyConfig_SetString(&cfg, &cfg.home, bin.c_str()));
    check(PyConfig_SetString(&cfg, &cfg.executable, file));
    check(PyConfig_SetString(&cfg, &cfg.run_module, L"asset_runtime"));
    check(PyWideStringList_Append(&cfg.module_search_paths, (bin / "Lib").c_str()));
    check(PyWideStringList_Append(&cfg.module_search_paths, bin.parent_path().c_str()));
    check(PyConfig_SetArgv(&cfg, argc, argv));
    check(Py_InitializeFromConfig(&cfg));
    PyConfig_Clear(&cfg);
    return Py_RunMain();
}
