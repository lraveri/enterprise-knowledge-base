.PHONY: pdf clean

pdf:
	mkdir -p build output
	tectonic --keep-logs --outdir build main.tex
	cp build/main.pdf output/main.pdf

clean:
	rm -rf build output
