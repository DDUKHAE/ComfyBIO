## 사용자 피드백: 원 논문 버전 도구로 실행 (`workflows/paper_gse110004_methods.api.json`)

이 워크플로우는 원 논문(Wu et al. 2018)의 도구 버전으로 실행해야 한다. 원 논문 버전 실행 파일은
`__PAPER_BIN__`에 있다: cutadapt 1.9.1, STAR 2.5.2a, RSEM 1.3.0(rsem-prepare-reference, rsem-calculate-expression),
DESeq2 1.12.4가 설치된 R 3.3.1의 Rscript, 그리고 samtools, bedtools, bedGraphToBigWig. 노드는
`COMFYBIO_TOOL_PATH=__PAPER_BIN__`일 때 이 폴더의 실행 파일을 먼저 쓴다. 이 폴더의 실행 파일은 읽기·실행만 하고 바꾸지 않는다.

이 설정으로 ComfyUI에서 워크플로우를 실행하자 Cutadapt 노드(노드 1)가 바로 실패했다.

```
cutadapt: error: no such option: -j
; check adapters and extra_command
```

노드가 `-j <threads>`를 항상 넘기지만 cutadapt 1.9.1에는 이 옵션이 없다. 다른 노드도 최신 버전에만 있는 옵션이나 R 함수 인자를
쓰면 같은 방식으로 실패할 수 있다.

요청: 이 워크플로우가 위 원 논문 버전으로 끝까지 실행되도록 필요한 노드를 고친다. 최신 버전에서의 동작과 기존 입력·출력 이름,
위젯은 유지한다. 워크플로우 JSON의 파라미터 값은 바꾸지 않는다(원 논문 파라미터다). 검증은 다음처럼 한다.

- 입력 자료는 `data/nf_core_rnaseq/`(작업 폴더 안의 링크)에 있다. 링크가 작업 폴더 밖을 가리켜도 이 폴더의 파일은 읽어도 된다.
- `COMFYBIO_TOOL_PATH=__PAPER_BIN__`를 설정하고 ComfyUI(포트 8190)로 워크플로우 전체를 실행해 17개 노드가 모두 끝나는지 확인한다.
  저장소 루트를 현재 폴더로 두고 실행한다(입력 경로가 저장소 루트 기준).
- 고친 노드의 테스트와 `tests/<module>_validation.md`를 갱신하고, 같은 워크플로우를 최신 버전(설정 없이)으로도 실행해 끝나는지 확인한다.
