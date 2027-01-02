# Test the whole application in Docker Desktop

These files install a second, complete copy of the application for tests and check it with one command. The copy has its
own namespace, database and demo data. Never use them for real data: the demo accounts are public.

| File | Purpose |
|---|---|
| [docker-desktop-values.yaml](docker-desktop-values.yaml) | Helm values: separate database accounts, demo mode, small resources |
| [cluster_check.py](cluster_check.py) | One result per finding F-01 to F-07, F-09 and F-10, run inside the cluster |

You need the CloudNativePG operator ([operations guide, 3.1](../../docs/en/operations.md)), three worker nodes and about
4 GiB of free memory. The commands are for PowerShell in the folder of the repository.

```powershell
# 1. build the image and copy it to the nodes (the cluster has its own image store)
docker build --provenance=false -t ctm-lab:lab .
docker save -o ..\ctm-lab.tar ctm-lab:lab
foreach ($n in "desktop-worker","desktop-worker2","desktop-worker3") { cmd /c "docker exec -i $n ctr -n k8s.io images import - < ..\ctm-lab.tar" }

# 2. install; the command returns when the database, the schema and the demo data are ready
helm upgrade --install ctmtest deploy/helm/cost-per-token-meter -n ctm-app-test --create-namespace -f deploy/lab/docker-desktop-values.yaml --timeout 20m

# 3. check, about five minutes later
Get-Content deploy/lab/cluster_check.py | kubectl -n ctm-app-test exec -i deploy/ctmtest-api -- python - http://ctmtest-api
Get-Content deploy/lab/cluster_check.py | kubectl -n ctm-app-test exec -i deploy/ctmtest-worker -- python - worker
Get-Content deploy/lab/cluster_check.py | kubectl -n ctm-app-test exec -i deploy/ctmtest-collector -- python - collector
```

Each command ends with `RESULT: n of n passed`. You can repeat them; every run adds its own test tenants (`check-...`).

F-08 concerns the operator and has its own test in the
[startup report](../../docs/remediation/regression/F-08/OPERATOR-STARTUP-REPORT.md).

To stop the copy and keep its data:

```powershell
kubectl -n ctm-app-test scale deployment ctmtest-api ctmtest-worker ctmtest-collector ctmtest-simulator --replicas=0
kubectl -n ctm-app-test annotate cluster ctmtest-pg cnpg.io/hibernation=on --overwrite
```
