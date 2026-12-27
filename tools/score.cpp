#include "ww_engine.h"
#include <cstdio>
#include <vector>
int main(int c,char**v){WW_NS::Engine e;e.begin();FILE*f=fopen(v[1],"rb"),*o=fopen(v[2],"wb");std::vector<int16_t>b(1280);while(fread(b.data(),2,1280,f)==1280){float s=e.step(b.data());fwrite(&s,4,1,o);}fclose(o);e.end();}
