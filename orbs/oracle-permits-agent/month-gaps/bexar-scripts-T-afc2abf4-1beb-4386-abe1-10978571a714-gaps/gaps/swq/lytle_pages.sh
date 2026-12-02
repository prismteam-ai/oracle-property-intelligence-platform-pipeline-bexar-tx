cd /tmp/gaps/swq/lytle
for p in $(seq 1 101); do U="https://www.civicgov4.com/tx_lytle/portal/index.php?r=permits/admin&Permits_page=$p&Permits_sort=id"; curl -s -m 40 -A 'Mozilla/5.0' -b cj.txt -c cj.txt "$U" -o page_$p.html; echo "$U -> page_$p.html" >> receipts.txt; sleep 2.2; done; echo DONE
