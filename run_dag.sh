A="docker compose exec -T airflow-scheduler airflow"
wait_done() { while true; do s=$($A dags list-runs -d phase3_iot_pipeline -o json 2>/dev/null | python3 -c "import sys,json; print(' '.join(x['state'] for x in json.load(sys.stdin)))"); echo "states: $s"; case "$s" in *failed*) echo STOPPED_FAILED; exit 1;; *queued*|*running*|"") sleep 15;; *) break;; esac; done; }
wait_done
for m in 2026-01 2026-02; do
  echo "== triggering $m"
  $A dags trigger phase3_iot_pipeline --conf "{\"month\": \"$m\"}" > /dev/null 2>&1
  sleep 20
  wait_done
done
echo ALL_DONE
