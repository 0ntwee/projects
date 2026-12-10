#!/usr/bin/env bash
# wifichan.sh — занятость Wi-Fi каналов столбцами
# usage: sudo ./wifichan.sh wlan0
IFACE="${1:-$(iw dev 2>/dev/null | awk '/Interface/{print $2; exit}')}"
[ -z "$IFACE" ] && { echo "Usage: sudo $0 <iface>"; exit 1; }

scan=$(iw dev "$IFACE" scan 2>/dev/null)
[ -z "$scan" ] && { echo "iw scan failed — try: sudo $0 $IFACE"; exit 1; }

echo "$scan" | awk -v iface="$IFACE" '
function band(f){ if(f>=2400&&f<=2500)return "2.4"; if(f>=5000&&f<=5899)return "5"; if(f>=5925&&f<=7125)return "6"; return "" }
function chan(f){
  if(f==2484) return 14
  if(f>=2412&&f<=2472) return (f-2407)/5
  if(f>=5000&&f<=5899) return (f-5000)/5
  if(f>=5925&&f<=7125) return (f-5950)/5
  return 0
}
/freq:/{f=$2+0; b=band(f); if(b=="")next; c=chan(f); if(c<=0)next;
        cnt[b,c]++; total++; if(cnt[b,c]>mx[b]) mx[b]=cnt[b,c]}
END{
  print "── " iface "  networks: " total "   " strftime("%H:%M:%S")
  split("2.4 5 6", bands, " "); bw=40
  for(bi=1;bi<=3;bi++){
    b=bands[bi]; if(mx[b]==0) continue
    print ""; print "  " (b=="2.4"?"2.4 GHz":b=="5"?"5 GHz":"6 GHz")
    n=0; for(k in cnt){split(k,p,SUBSEP); if(p[1]==b) ch[++n]=p[2]+0}
    for(i=1;i<=n;i++)for(j=i+1;j<=n;j++)if(ch[i]>ch[j]){t=ch[i];ch[i]=ch[j];ch[j]=t}
    for(i=1;i<=n;i++){
      c=ch[i]; k=b SUBSEP c
      bl=int(cnt[k]/mx[b]*bw); if(bl<1)bl=1
      bar=""; for(x=0;x<bl;x++) bar=bar "█"
      printf "   %4d  %2d  %s\n", c, cnt[k], bar
    }
    delete ch
  }
}'
