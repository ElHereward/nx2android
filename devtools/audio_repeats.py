# repeats, gaps and silence in a DM_AUDREN_DUMP recording (stereo int16, 48 kHz, 240-sample blocks)
import sys
from collections import Counter
d=open(sys.argv[1],'rb').read(); B=960; b=[d[i:i+B] for i in range(0,len(d)-B+1,B)]; z=bytes(B)
s=[x!=z for x in b]; n=sum(s); lag=Counter()
for i,x in enumerate(b):
    if not s[i]: continue
    for k in range(1,17):
        if i>=k and b[i-k]==x: lag[k]+=1; break
gaps=sum(1 for i in range(1,len(b)-1) if not s[i] and s[i-1] and s[i+1])
print(f'{sys.argv[2]}: {len(b)*.005:.0f} s, {n*.005:.0f} s with sound; repeated blocks {sum(lag.values())} = {100*sum(lag.values())/max(1,n):.1f}% (lags {dict(lag.most_common(4))}); single silent blocks inside sound {gaps}')
