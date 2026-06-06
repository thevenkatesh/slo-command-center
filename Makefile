.PHONY: test run crossplane-apply crossplane-claim

test:
	python3 -m unittest discover -s tests -v

run:
	PYTHONPATH=src python3 -m slo_command_center --port 8010

crossplane-apply:
	kubectl apply -f infra/crossplane/packages
	kubectl apply -f infra/crossplane/rbac
	kubectl apply -f infra/crossplane/apis
	kubectl apply -f infra/crossplane/compositions

crossplane-claim:
	kubectl apply -f infra/crossplane/claims/demo-sre-command-center.yaml

