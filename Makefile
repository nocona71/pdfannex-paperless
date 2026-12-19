.PHONY: test test-fast conformance core-dependency package clean
test:
	shellcheck scripts/package scripts/install-texmfhome-tds.sh
	python3 test_core_dependency.py
	python3 test_paperless.py
	python3 test_integration.py
	python3 test_package.py

test-fast:
	python3 test_core_dependency.py
	python3 test_package.py

# Generic Resolver Protocol 1 check against the fake pngx (no server).
# test_paperless.py runs the same check; this target is for CI and humans.
conformance:
	python3 testsupport/run_conformance.py

core-dependency:
	python3 core_dependency.py

package:
	./scripts/package

clean:
	l3build clean
	rm -f pdfannex-paperless-ctan.zip ctan/pdfannex-paperless-doc.pdf
