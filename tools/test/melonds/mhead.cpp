// mhead ROM OUTDIR "frame:KEYS ..." -> runs a melonDS direct boot; writes OUTDIR/fNNNN.ppm at listed frames
// spec items: "shot@N" screenshot at frame N; "KEY@N" press KEY (A,B,START,...) for 6 frames from N; "end@N"
#include "NDS.h"
#include "NDSCart.h"
#include "Args.h"
#include "SPI_Firmware.h"
#include <cstdio>
#include <vector>
#include <string>
#include <map>
#include <memory>
using namespace melonDS;
static void ppm(const char* p, u32* top, u32* bot) {
    FILE* f = fopen(p, "wb"); fprintf(f, "P6 256 384 255\n");
    for (int s = 0; s < 2; s++) { u32* b = s ? bot : top; for (int i = 0; i < 256*192; i++) { u32 c = b[i]; u8 px[3] = {u8(c>>16), u8(c>>8), u8(c)}; fwrite(px, 1, 3, f); } }
    fclose(f);
}
int main(int argc, char** argv) {
    FILE* f = fopen(argv[1], "rb"); fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    auto data = std::make_unique<u8[]>(n); fread(data.get(), 1, n, f); fclose(f);
    std::string out = argv[2];
    std::map<int, std::vector<std::string>> ev; int end = 0;
    for (int i = 3; i < argc; i++) { std::string s = argv[i]; auto at = s.find('@'); int fr = atoi(s.c_str() + at + 1); ev[fr].push_back(s.substr(0, at)); if (fr > end) end = fr; }
    NDSArgs args; args.JIT = std::nullopt;
    args.Firmware = Firmware(0);
    auto ndsp = std::make_unique<NDS>(std::move(args)); NDS& nds = *ndsp;
    auto cart = NDSCart::ParseROM(std::move(data), n);
    if (!cart) { fprintf(stderr, "ParseROM failed\n"); return 1; }
    nds.Reset();
    nds.SetNDSCart(std::move(cart));
    nds.SetupDirectBoot("rom.nds");
    nds.Start();
    std::map<std::string, int> K = {{"A",0},{"B",1},{"SELECT",2},{"START",3},{"RIGHT",4},{"LEFT",5},{"UP",6},{"DOWN",7},{"R",8},{"L",9},{"X",10},{"Y",11}};
    int release = -1;
    for (int fr = 1; fr <= end; fr++) {
        if (fr == release) { nds.SetKeyMask(0xFFF); release = -1; }
        for (auto& e : ev[fr]) {
            if (K.count(e)) { nds.SetKeyMask(0xFFF & ~(1u << K[e])); release = fr + 6; }
        }
        nds.RunFrame();
        for (auto& e : ev[fr]) if (e == "shot" || e == "end") {
            void *t, *b; nds.GPU.GetFramebuffers(&t, &b);
            char p[512]; snprintf(p, sizeof p, "%s/f%05d.ppm", out.c_str(), fr); ppm(p, (u32*)t, (u32*)b);
            printf("frame %d ARM9 PC %08x ARM7 PC %08x  [027f6dd8]=%08x  arm7 entry word %08x\n", fr, nds.ARM9.R[15], nds.ARM7.R[15],
                   nds.ARM7Read32(0x027f6dd8), nds.ARM7Read32(0x02380000));
        }
    }
    return 0;
}
