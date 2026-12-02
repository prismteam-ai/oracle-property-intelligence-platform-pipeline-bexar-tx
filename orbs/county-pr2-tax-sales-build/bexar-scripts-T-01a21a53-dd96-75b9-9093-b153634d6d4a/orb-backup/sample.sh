#!/bin/bash
# every 15 s: cpu busy % (all 16 cores), mem available, /dev/shm free, disk free, rx/tx MB/s
read -r _ a b c d e f g h _ < /proc/stat; t0=$((a+b+c+d+e+f+g+h)); i0=$((d+e))
n0=$(awk '/eth0|ens/{print $2+$10}' /proc/net/dev | head -1)
while true; do sleep 15
 read -r _ a b c d e f g h _ < /proc/stat; t1=$((a+b+c+d+e+f+g+h)); i1=$((d+e))
 n1=$(awk '/eth0|ens/{print $2+$10}' /proc/net/dev | head -1)
 echo "$(date -u +%H:%M:%S) cpu $(( 100*((t1-t0)-(i1-i0))/(t1-t0) ))% iowait-incl idle; memavail $(awk '/MemAvailable/{printf "%.1fG",$2/1048576}' /proc/meminfo) shm-free $(df -h /dev/shm|awk 'NR==2{print $4}') disk-free $(df -h ~|awk 'NR==2{print $4}') net $(( (n1-n0)/15/1048576 ))MB/s top: $(ps -eo pcpu,comm --sort=-pcpu | sed -n 2,4p | awk '{printf "%s:%s ",$2,$1}')"
 t0=$t1; i0=$i1; n0=$n1
done
