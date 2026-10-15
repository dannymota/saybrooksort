#include "saybrook.hpp"
#include <random>
#include <cstdio>
#include <cmath>
static unsigned long long CNT=0;
int main(){
  for(size_t n: {100000ul,1000000ul}){
    double lf=std::lgamma((double)n+1)/std::log(2.0);
    std::mt19937_64 g(9);
    const char* names[]={"random","sorted","reversed","allequal","dup2","bands14","organ"};
    for(int f=0;f<7;f++){
      std::vector<long long> base(n);
      for(size_t i=0;i<n;i++){ switch(f){case 0: base[i]=g()>>1; break; case 1: base[i]=i; break; case 2: base[i]=n-i; break; case 3: base[i]=7; break; case 4: base[i]=g()&1; break; case 5: base[i]=(long long)(13-(i%14))*n+i; break; case 6: base[i]= i<n/2? i : n-i; break;} }
      int S=30; double s1=0,s2=0; unsigned long long mx=0,mn=~0ull, msg=0;
      for(int s=0;s<S;s++){ auto v=base; CNT=0; saybrook::Params p; p.PROBE=false; auto cmp=[](long long a,long long b){++CNT; return a<b;};
        saybrook::Sorter<long long,decltype(cmp)> so(cmp,1000+s,p); so.sort(v.data(),n); msg+=so.msort_groups;
        s1+=CNT; s2+=(double)CNT*CNT; mx=std::max(mx,CNT); mn=std::min(mn,CNT); }
      double m=s1/S, sd=std::sqrt(s2/S-m*m);
      printf("n=%zu %-9s mean C/n=%.4f kappa=%.4f sd=%.0f (%.2f sqrt n) range/n=[%.4f,%.4f] msort_groups=%llu\n",n,names[f],m/n,(m-lf)/n,sd,sd/std::sqrt((double)n),mn/(double)n,mx/(double)n,msg);
    }
  }
}
