bootstrap:
	pip install -e .

project-refresh:
	patchclaw project refresh

test:
	pytest -q

inspect:
	patchclaw patch inspect --patch-id $(PATCH_ID)
