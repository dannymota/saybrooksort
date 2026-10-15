import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from saybrook import Saybrook
from collections import Counter
import math
for (n,K) in [(7,3),(6,4),(16,14)]:
    S=Saybrook(lambda a,b:a<b, seed=99, K=K)
    T=200000 if n<16 else 100000
    cnt=Counter(tuple(S.deal(n)[0]) for _ in range(T))
    q,r=divmod(n,K); t=[q+(1 if c>=K-r else 0) for c in range(K)]
    M=math.factorial(n)//math.prod(math.factorial(x) for x in t)
    exp=T/M; chi=sum((v-exp)**2/exp for v in cnt.values())+(M-len(cnt))*exp
    print('n=%d K=%d labelings=%d seen=%d chi2=%.1f df=%d (z=%.2f)'%(n,K,M,len(cnt),chi,M-1,(chi-(M-1))/math.sqrt(2*(M-1))))
