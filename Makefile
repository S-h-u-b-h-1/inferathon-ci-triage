PYTHON ?= python3
export PYTHONPATH := src:$(PYTHONPATH)

.PHONY: test demo demo-sie benchmark compare-sie check audit-real reproduce-real demo-agent benchmark-agent

test:
	$(PYTHON) -m pytest -q tests

demo:
	$(PYTHON) -m citriage.cli demo --mode fixture

demo-sie:
	$(PYTHON) -m citriage.cli compare-sie --repeats 1

demo-agent:
	$(PYTHON) -m citriage.cli demo-agent --mode sie --approve --prepare

benchmark-agent:
	$(PYTHON) -m citriage.cli benchmark-agent --repeats 21 --verify --approve

compare-sie:
	$(PYTHON) -m citriage.cli compare-sie --repeats 21 --prepare --verify --approve-trusted-repos --output artifacts/sie-comparison.json

benchmark:
	$(PYTHON) -m citriage.cli benchmark --manifest samples/benchmark-controlled.json

check: test benchmark demo

audit-real:
	$(PYTHON) -m citriage.cli audit-real --results cases/real-ci/verified-reproduction/report.json

reproduce-real:
	$(PYTHON) -m citriage.cli audit-real --prepare --reproduce --approve-trusted-repos --output artifacts/real-ci-rerun
