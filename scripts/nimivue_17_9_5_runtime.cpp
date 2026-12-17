// Disposable native runtime smoke fixtures. No real media, accounts or network.
#include <algorithm>
#include <atomic>
#include <cstring>
#include <dlfcn.h>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <numeric>
#include <regex>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#include <unistd.h>

struct Base { virtual ~Base() = default; virtual int value() const = 0; };
struct Derived final : Base { int value() const override { return 42; } };
std::string fixture_message();
void fixture_throw();
std::unique_ptr<Base> fixture_object();
void fixture_set_tls(std::atomic<int>* count);

#ifdef BUILD_FIXTURE
std::string fixture_message() { return std::string("Nimivue:") + std::string(32, 'A'); }
void fixture_throw() { throw std::runtime_error("native-cross-dso"); }
std::unique_ptr<Base> fixture_object() { return std::make_unique<Derived>(); }
struct TLS { std::atomic<int>* count = nullptr; ~TLS() { if (count) count->fetch_add(1); } };
thread_local TLS tls;
void fixture_set_tls(std::atomic<int>* count) { tls.count = count; }
#else
static void require(bool ok, const std::string& label) {
    if (!ok) throw std::runtime_error("FAIL: " + label);
    std::cout << "PASS: " << label << "\n";
}
int main(int argc, char** argv) {
    static_assert(sizeof(void*) == 4, "must execute a 32-bit binary");
    if (argc < 2) return 2;
    const std::string root = argv[1];
    try {
        require(sizeof(void*) == 4, "32-bit process");
        const long page = sysconf(_SC_PAGESIZE);
        require(page == 4096 || page == 16384, "supported guest page size");
        std::cout << "PAGE_SIZE=" << page << "\n";
        Dl_info info{};
        void* addr = dlsym(RTLD_DEFAULT, "_ZSt9terminatev");
        require(addr && dladdr(addr, &info) && info.dli_fname &&
                std::string(info.dli_fname) == root + "/libc++_shared.so", "selected C++ runtime loaded");
        require(fixture_message() == std::string("Nimivue:") + std::string(32,'A'), "cross-DSO string");
        bool caught = false;
        try { fixture_throw(); } catch (const std::runtime_error& e) { caught = std::string(e.what()) == "native-cross-dso"; }
        require(caught, "cross-DSO exception");
        auto object = fixture_object();
        require(object && object->value() == 42 && dynamic_cast<Derived*>(object.get()), "cross-DSO virtual dispatch and RTTI");
        std::vector<int> v{4,9,1,8,2,7};
        std::sort(v.begin(),v.end());
        require(v == std::vector<int>({1,2,4,7,8,9}) && std::accumulate(v.begin(),v.end(),0)==31, "vector sort and allocation");
        std::string text="abcdef"; text.insert(2,text,1,3);
        require(text=="abbcdcdef", "overlapping string insert");
        char m[]="abcdef"; std::memmove(m+1,m,5);
        require(std::string(m)=="aabcde", "overlapping memmove");
        require(std::regex_match(std::string("NIMI-2026"),std::regex("[A-Z]+-[0-9]+")), "regex");
        std::atomic<int> destructed{0}, value{0};
        std::thread t([&]{fixture_set_tls(&destructed); value.store(73);});
        t.join();
        require(destructed.load()==1 && value.load()==73, "thread and cross-DSO TLS destruction");
        std::string path = root + "/native-fixture.txt";
        {std::ofstream f(path); f << "NIMIVUE_NATIVE_FIXTURE"; require(bool(f),"file write");}
        {std::ifstream f(path); std::string read; f >> read; require(read=="NIMIVUE_NATIVE_FIXTURE","file read");}
        require(std::filesystem::file_size(path)==22 && std::filesystem::remove(path),"filesystem operations");
        for (int i=2;i<argc;++i) {
            const std::string name=argv[i];
            void* handle=dlopen((root+"/"+name).c_str(),RTLD_NOW|RTLD_LOCAL);
            if (!handle) { const char* err=dlerror(); throw std::runtime_error("cannot load "+name+": "+(err?err:"unknown")); }
            require(handle!=nullptr,"load "+name);
            if (name=="libavutil.so" || name=="libavcodec.so" || name=="libavformat.so") {
                std::string symbol=name.substr(3,name.size()-6)+"_version";
                auto version=reinterpret_cast<unsigned(*)()>(dlsym(handle,symbol.c_str()));
                require(version && version()>0,"FFmpeg "+symbol);
                std::cout << symbol << "=" << version() << "\n";
            }
        }
        std::cout << "PASS: native runtime fixture complete\n";
    } catch (const std::exception& e) {
        std::cerr << e.what() << "\n";
        return 1;
    }
}
#endif
