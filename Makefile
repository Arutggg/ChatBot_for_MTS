PY ?= python3

.PHONY: all business ab funnel eval audit test

all: test business ab funnel eval audit

test:
	$(PY) analytics/lead_scoring.py

business:
	$(PY) analytics/business_case.py > /dev/null && echo "-> analytics/outputs/business_case.md"

ab:
	$(PY) analytics/ab_test_design.py

funnel:
	$(PY) analytics/generate_synthetic_data.py
	$(PY) analytics/funnel_report.py > /dev/null && echo "-> analytics/outputs/funnel_report.md"

eval:
	$(PY) analytics/eval_report.py > /dev/null && echo "-> analytics/outputs/eval_report.md"

audit:
	$(PY) analytics/kb_audit.py > /dev/null && echo "-> analytics/outputs/kb_audit.md"
