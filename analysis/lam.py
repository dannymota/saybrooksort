import math
from exact import beta, I, Mg, R, lf, make
# 1) STL lower_bound leaf depths: check two-level & mean = beta(M)
def depths(n):  # n elements, n+1 outcomes; return list of comparison counts per outcome
    out=[]
    for target in range(n+1):
        first=0; ln=n; c=0
        while ln>0:
            half=ln>>1; c+=1
            if first+half < target: first+=half+1; ln-=half+1
            else: ln=half
        assert first==target
        out.append(c)
    return out
bad=0
for n in range(0,5000):
    d=depths(n); M=n+1
    if max(d)-min(d)>1 or abs(sum(d)/M-beta(M))>1e-9: bad+=1
print('lower_bound two-level & mean==beta for all M<=5000:', bad==0)
eps=lambda M: beta(M)-math.log2(M)
print('eps max over M<=1e5: %.5f'%max(eps(M) for M in range(1,100001)))
# 2) asymptotic per-member round loss lambda(rho): geometric occupancy q=rho/(1+rho)
def lam(rho):
    q=rho/(1+rho); EI=0.0; k=2; pk=(1-q)*q**2
    while pk>1e-18:
        EI+=pk*I(k); k+=1; pk*=q
    credit=((1+rho)*math.log2(1+rho)-rho/math.log(2))/rho
    return EI/rho-credit
for c in range(1,14): print('round ratio 1/%d: lambda=%.4f  (0.279*rho=%.4f)'%(c,lam(1/c),0.279/c))
S=sum(lam(1/c) for c in range(2,14))
print('sum_{c=2..13} lambda(1/c)=%.4f'%S)
# merge loss per element at 1:1 -> 0 asymptotically; kappa upper bound with eps_max
emax=0.08607
kbar=((12/14)*emax+S/14)/(12/14)
print('kappa_bar (eps_max)=%.4f   kappa_mean(eps avg 0.0566)=%.4f'%(kbar,((12/14)*0.0566+S/14)/(12/14)))
# finite check: exact per-round loss vs asymptotic at moderate sizes
for P,m in [(2000,1000),(20000,10000),(26000,2000),(200000,15384)]:
    l=R(P,m,32)-(lf(P+m)-lf(P)); print(P,m,'loss/m=%.4f eps=%.4f lam=%.4f'%(l/m,eps(P+1),lam(m/(P+1))))
