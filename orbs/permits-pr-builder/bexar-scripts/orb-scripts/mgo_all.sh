#!/bin/bash
# Run mgo_city_link.py for every MGO city. usage: mgo_all.sh <out-subdir> [extra env assignments...]
# out: ~/bexar-in/next/mgo-<city>/<out-subdir>/
S=/home/user/workspace/.amp/in/orb-backup/mgo_city_link.py; PY=~/bexar-data/venv/bin/python3; N=~/bexar-in/next; OUTD=$1; shift
run() { local d=$1; shift; mkdir -p $N/$d/$OUTD; (cd /tmp && env "$@" "${EXTRA[@]}" $PY -I $S $N/$d/x $N/$d/$OUTD > $N/$d/$OUTD.log 2>&1); echo "$d $?"; }
EXTRA=("$@")
run mgo-liveoak MGO_CITY_DIR=live-oak MGO_PREFIX=LO MGO_ZIPS=78233,78148,78154 MGO_CITY_NAME="LIVE OAK" MGO_HOLD_STATUSES="Expired"
run mgo-alamoheights MGO_CITY_DIR=alamo-heights MGO_PREFIX=AH MGO_CITY_NAME="ALAMO HEIGHTS"
run mgo-terrellhills MGO_CITY_DIR=terrell-hills MGO_PREFIX=TH MGO_ZIPS=78209,78218 MGO_CITY_NAME="TERRELL HILLS" MGO_HOLD_STATUSES=Closed
run mgo-windcrest MGO_CITY_DIR=windcrest MGO_PREFIX=WC MGO_ZIPS=78239 MGO_CITY_NAME=WINDCREST MGO_HOLD_STATUSES=Closed,Open
run mgo-shavanopark MGO_CITY_DIR=shavano-park MGO_PREFIX=SP MGO_ZIPS=78231,78230,78249 MGO_CITY_NAME="SHAVANO PARK"
run mgo-olmospark MGO_CITY_DIR=olmos-park MGO_PREFIX=OP MGO_ZIPS=78212,78209 MGO_CITY_NAME="OLMOS PARK" MGO_SAME_PERMIT_HOST=olmosparktx.api.civicclerk.com ${OP_EXTRA}
run mgo-hcv MGO_CITY_DIR=hill-country-village MGO_PREFIX=HCV MGO_ZIPS=78232,78216 MGO_CITY_NAME="HILL COUNTRY VILLAGE" ${HCV_EXTRA}
