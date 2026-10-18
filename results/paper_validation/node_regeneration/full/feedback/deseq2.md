## 사용자 피드백: DESeq2 노드 (`nodes/deseq2.py`)

`workflows/paper_gse110004_methods.api.json`을 ComfyUI에서 실행하자 DESeq2 노드(노드 7)가 실패했다.
이 워크플로우는 RSEM `genes.results`를 Tximport(`counts_from_abundance=no`)로 모아 RSEM expected_count 행렬을 만들고,
그 행렬로 DESeq2를 실행한다 (Wu et al. 2018 Methods: RSEM expected_count에 DESeq2 적용).

```
DESeq2 failed (exit 1): using counts and average transcript lengths from tximport
Error in DESeqDataSetFromTximport(list(counts = cts, abundance = cts,  :
  all(lengths > 0) is not TRUE
Calls: DESeqDataSetFromTximport -> stopifnot
Execution halted
```

문제:
1. 입력이 Tximport 출력이면 노드가 항상 `DESeqDataSetFromTximport`(평균 전사체 길이 보정)를 쓰고, 끌 방법이 없다.
   이 분석은 카운트 행렬을 그대로 쓰는 `DESeqDataSetFromMatrix`(반올림한 카운트)가 필요하다.
2. RSEM 결과에는 유효 길이가 0인 유전자가 있어 길이 보정 경로는 이 입력에서 실행조차 되지 않는다.

요청: 사용자가 Tximport 출력에 대해서도 카운트 행렬만 쓰는 경로를 고를 수 있게 하고, 길이 보정 경로를 쓸 때
길이가 0인 유전자가 있어도 실패하지 않거나 원인을 알려 주는 오류를 내게 고친다. 기존 입력·출력 이름과 위젯은 유지한다.
위 워크플로우를 ComfyUI로 다시 실행해 DESeq2 노드가 끝까지 도는지 확인하고, 테스트와 `tests/deseq2_validation.md`를 갱신한다.
