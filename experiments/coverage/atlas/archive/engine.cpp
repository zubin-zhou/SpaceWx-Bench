#include <vector>
#include <algorithm>
#include <random>
#include <numeric>
#include <cstdint>
using namespace std;
using I=int64_t;
#define API extern "C" __declspec(dllexport)
const I inf=I(1)<<59;
// D[i, previous suffix] adds score when i is removed. Minimum with at most K files, R runs (0 unrestricted).
API I minimum(int n,int S,int K,int R,int *gap,I *D,int *out){
 int W=(K+1)*S, N=W*(R+1);
 vector<I>a(N,inf),b(N);
 vector<unsigned char>tr(size_t(N)*n);
 a[0]=0;
 for(int i=0;i<n;i++){
  fill(b.begin(),b.end(),inf);
  for(int r=0;r<=R;r++)for(int k=r;k<=K;k++)for(int z=0;z<S;z++){
   int j=r*W+k*S, u=z*2%S;
   I x=a[j+z];if(x==inf)continue;
   if(x<b[j+u]){b[j+u]=x;tr[i*N+j+u]=z;}
   int h=R&&(gap[i]||!(z&1));
   if(k==K||r+h>R)continue;
   j+=h*W+S+u+1;x+=D[i*S+z];
   if(x<b[j]){b[j]=x;tr[i*N+j]=z;}
  }
  swap(a,b);
 }
 int j=min_element(a.begin(),a.end())-a.begin();I best=a[j];
 for(int i=n-1;i>=0;i--){
  int z=tr[i*N+j],v=j%S;
  out[i]=v&1;
  j+=z-v-out[i]*(S+W*(R&&(gap[i]||!(z&1))));
 }
 return j==0?best:inf;
}
// Greedy: add the best improving disjoint contiguous block each round.
API I greedy(int n,int S,int K,int R,int *gap,I *D,int *out){
 int w=0;while((1<<w)<S)w++;
 int left=K; I val=0;
 vector<int>prev(n);
 while(left>0){
  int start=-1,len=0; I best=0;
  for(int i=0;i<n;i++){
   I d=0;
   for(int j=i;j<min(n,i+left)&&!out[j]&&(j==i||!gap[j]);j++){
    int mask=(1<<min(w,j-i))-1;
    d+=D[j*S+(prev[j]|mask)];
    for(int l=j+1;l<=min(n-1,j+w);l++)if(out[l]){
     int u=prev[l]|((mask<<(l-j))&(S-1));
     d+=D[l*S+(u|(1<<(l-j-1)))]-D[l*S+u];
    }
    if(d<best || (d==best && d<0 && j-i+1<len)){best=d;start=i;len=j-i+1;}
   }
  }
  if(!len)break;
  fill(out+start,out+start+len,1);
  val+=best;left-=len;
  for(int i=1;i<n;i++)prev[i]=(2*prev[i-1]+out[i-1])%S;
  if(R&&!--R)break;
 }
 return val;
}
// One stream per calendar. Draw a random composition, then place runs uniformly among legal starts by rejection.
API int sample(int n,int S,int K,int R,int *gap,I *D,int m,int seed,int B,I *out){
 mt19937 rng(seed);int w=0;while((1<<w)<S)w++;
 vector<int>used(n),ids(K),spl(K),perm(K),shape(K+1),order(K);
 iota(order.begin(),order.end(),1);
 for(int b=0;b<B;b++){
  if(b%K==0)shuffle(order.begin(),order.end(),rng);
  int k=order[b%K],r=1+((b/K+seed)%min(k,R?R:k));
  iota(perm.begin(),perm.begin()+k-1,1);
  shuffle(perm.begin(),perm.begin()+k-1,rng);
  copy(perm.begin(),perm.begin()+r-1,spl.begin());sort(spl.begin(),spl.begin()+r-1);spl[r-1]=k;
  int a=0;
  for(int j=0;j<r;j++){
   int len=spl[j]-a;
   for(int tries=0;;tries++){
    if(tries>10000)return -1;
    int i=uniform_int_distribution<int>(0,n-len)(rng);
    if((i&&used[i-1]&&!gap[i])||(i+len<n&&used[i+len]&&!gap[i+len]))continue;
    bool ok=true;
    for(int l=i;l<i+len;l++)if(used[l]||(l>i&&gap[l])){ok=false;break;}
    if(!ok)continue;
    for(int l=i;l<i+len;l++){ids[a++]=l;used[l]=1;}
    break;
   }
  }
  int runs=0;
  for(int j=0;j<a;j++){
   int i=ids[j],z=0;
   runs+=int(!i||gap[i]||!used[i-1]);
   for(int l=1;l<=min(i,w);l++)z|=used[i-l]<<(l-1);
   I *p=D+(i*S+z)*m;
   for(int h=0;h<m;h++)out[b*m+h]+=p[h];
  }
  if(a!=k||runs!=r)return -2;
  for(int j=0;j<a;j++)used[ids[j]]=0;
 }
 return 0;
}
