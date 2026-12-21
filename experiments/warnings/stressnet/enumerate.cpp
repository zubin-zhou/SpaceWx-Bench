// Independent scan. Extend runs one file at a time using the original local state tables.
#include <algorithm>
#include <array>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <vector>
using namespace std;
using V=array<long long,3>;
V sum(V a,const V& b) {for(int k=0;k<3;k++)a[k]+=b[k];return a;}
struct Stats {
 long long counts[8]={},near[3]={},certain=0,possible=0;
 int minimum=100000;
 array<int,4> witness{};
 void add(const V& v,const V& base,const V& tolerance,int i,int a,int j,int b){
    int pat=0,may=0,must=0;
    for(int k=0;k<3;k++){
       long long margin=base[k]>0?v[k]:-v[k];
       if(margin<0)pat|=1<<k;
       if(margin<=tolerance[k])may++;
       if(margin< -tolerance[k])must++;
       if(llabs(margin)<=tolerance[k])near[k]++;
    }
    ++counts[pat];
    possible+=may==3;
    certain+=must==3;
    if(pat==7 && a+b<minimum){minimum=a+b;witness={i,a,j,b};}
 }
 void write(){
    for(auto v:counts)cout<<v<<" ";
    for(auto v:near)cout<<v<<" ";
    cout<<certain<<" "<<possible<<" "<<(minimum==100000?0:minimum);
    for(int i:witness)cout<<" "<<i;
    cout<<"\n";
 }
};
int main(){
 int n,cap;
 while(cin>>n>>cap){
    V tolerance{},base{};
    for(auto &v:tolerance)cin>>v;
    vector<int> cuts(n+1);
    for(int r=0;r<n;r++){int x;cin>>x;cuts[r+1]=cuts[r]+x;}
    vector<array<V,16>> states(n+3);
    for(int i=0;i<n;i++){
      for(auto& a:states[i])for(auto& v:a)cin>>v;
      base=sum(base,states[i][0]);
    }
    if(!cin||!base[0]||!base[1]||!base[2])return 2;
    vector<array<V,8>> inc(n);
    for(int i=0;i<n;i++)for(int mask=0;mask<8;mask++){
        for(int d=0;d<4;d++){
            int past=(mask<<(1+d))&15;
            for(int k=0;k<3;k++)
               inc[i][mask][k]+=states[i+d][past|(1<<d)][k]-states[i+d][past][k];
        }
    }
    Stats ordered,clock;
    for(int i=0;i<n;i++){
       V first=base;
       int m=0;
       for(int a=1;a<=cap&&i+a<=n;a++){
          first=sum(first,inc[i+a-1][m]);
          m=((m<<1)|1)&7;
          int breaks=cuts[i+a]-cuts[i+1];
          ordered.add(first,base,tolerance,i,a,0,0);
          if(breaks<=1)clock.add(first,base,tolerance,i,a,0,0);
          if(a==cap)continue;
          for(int j=i+a+1;j<n;j++){
             int gap=j-i-a;
             int t=gap>=3?0:((m<<gap)&7);
             V both=first;
             for(int b=1;a+b<=cap&&j+b<=n;b++){
                both=sum(both,inc[j+b-1][t]);
                t=((t<<1)|1)&7;
                ordered.add(both,base,tolerance,i,a,j,b);
                if(breaks==0 && cuts[j+b]==cuts[j+1])clock.add(both,base,tolerance,i,a,j,b);
             }
          }
       }
    }
    ordered.write();clock.write();cout.flush();
 }
}
