#!/bin/bash
# list permit-like captured documents in a CDX dump
grep -i -E 'permit|building|inspect|construct|activity|monthly|occupan|cert.?of|bldg|development.?(services|report)|code.?report' "$1" | grep -i -E '\.(pdf|xls|xlsx|csv|doc|docx)|DocumentCenter/View|ViewFile|download|uploads' | grep -v -i -E 'applica|form|checklist|guide|fee.?sched|handout|requirement|ordinance|instruct' | awk '{print $2}' | sort -u
