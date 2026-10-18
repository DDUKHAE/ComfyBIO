# RSEM 검증 결과

`RSEMPrepareReference`, `RSEMCalculateExpression`을 `nodes/rsem.py`에 구현하고 `nodes/registry.py`에 등록했다. 기존 workflow의 입력 키 및 출력 포트 이름/순서를 유지한다. 참조는 폴더로, 유전자/전사체 정량은 샘플별 경로 목록으로 전달한다. 가닥 방향은 명시적으로 선택해야 한다. FASTA 목록은 하나의 참조로 합치며, BAM/SAM/CRAM 파일/폴더/목록은 샘플별로 처리한다. 추가 옵션은 shlex로 분리하여 셸 없이 전달한다. 관리되는 옵션은 위젯으로 지정한다. 명령 기록, 실행 오류, 누락 출력, 기존 출력에 의한 거짓 성공을 검사한다.

변경 파일:
- nodes/rsem.py (신규), nodes/registry.py
- tests/test_standalone_rsem.py (신규), tests/official_data.json
- tests/test_standalone_hisat2_rsem.py: 누락 실행 파일 검사를 find_tool 패치로 변경
- tests/test_standalone_batch_samples.py: 완전한 참조와 두 정량 출력 fixture, 현재 SamtoolsSort 실행 함수 시그니처에 맞춤
- tests/rsem_validation.md (이 보고서)

## 도구와 환경

[Bioconda 패키지 rsem](https://bioconda.github.io/recipes/rsem/README.html)의 최신 upstream 버전은 1.3.3이다. 이 저장소의 bulk_rna_seq.yaml도 rsem=1.3.3으로 고정되어 있으나, 실제 `/home/ydj/miniforge3/envs/bulk_rna_seq/bin/rsem-calculate-expression --version`은 `Current version: RSEM v1.3.1`을 반환한다. 검증 결과는 이 실행 파일 기준이다. 기록: `_runs/rsem/version.json`. 패키지 메타데이터는 열지 않았으며 환경의 패키지 버전 자체를 1.3.3으로 단정하지 않는다.

환경/YAML 설치 또는 변경은 하지 않았다. 두 실행 파일의 DEFAULT_TOOL_ENV_MAPPINGS는 이미 bulk_rna_seq로 등록되어 있어 변경하지 않았다. 도움말 전체는 `_runs/rsem/prepare-help.txt`, `_runs/rsem/expression-help.txt`에 보관했다. 이 둘은 독립 실행 명령이며 각각 노드 하나로 구현했다. 보조 명령은 이번 요청의 대상이 아니다. 연결용 STAR는 2.7.11b, BAM 비교용 samtools는 1.24이다.

## 데이터와 비교

공식 [deweylab/RSEM tests](https://github.com/deweylab/RSEM/tree/800234e0d25d16bf7042804604c4371f12b96d9e/tests)의 SARS-CoV-2 FASTA, GTF, 전체 paired FASTQ를 사용했다. 참조 기대 출력 6개도 같은 커밋의 tests/gold/single_end/star/reference에서 가져왔다. 모든 주소와 SHA256은 tests/official_data.json의 rsem_* 항목에 등록했고 fetch_official_data로 받았다. data/는 변경하지 않았다.

참조 생성, single-end 정량, paired-end 정량을 각각 동일 입력/인자 및 스레드 2개로 CLI에서 3회 실행했다. 각 명령에 대응하는 단일 노드 워크플로우를 ComfyUI 0.37.0의 8190 포트 /prompt로 실행했다. 모든 제출의 node_errors가 비었고 실제 출력 파일을 확인했다. commands.jsonl과 독립 CLI argv는 출력 경로를 정규화하면 동일하다.

- 참조 6개: CLI 반복 차이 0, API 차이 0, 공식 gold와 바이트 일치. 제외한 줄 없음.
- 정량: genes.results, isoforms.results, stat의 cnt/model/theta 및 transcript BAM을 비교. CLI 3회 반복 차이 0이므로 허용 범위 0. API 결과도 차이 0.
- BAM은 SAM으로 디코딩하여 비교하고 실행 명령/출력 경로가 담긴 @PG 줄을 제외했다. 다른 정량/통계 줄은 제외하지 않았다. stdout/stderr 실행 로그는 생물학적 결과 비교 대상이 아니다.
- 정량의 upstream gold는 STAR 2.7.6a를 고정한 raw-read 파이프라인 결과이다. 이번 검증은 현재 STAR로 만든 동일 transcriptome BAM에 대한 alignments 모드이므로 동일 BAM/동일 인자의 독립 CLI 실행을 기준으로 썼다.

최종 비교 증거: `_runs/rsem/final-pytest/rsem_reference0/comparison.json`, `test_live_expression_*/comparison.json`. 모든 argv, CLI 로그, 제출/실행 이력과 파일도 같은 디렉터리에 있다.

## 연결과 전체 검사

STARAlignReads → RSEMCalculateExpression → Tximport의 실제 API 워크플로우를 실행했다. `zeta,alpha` 두 샘플을 이름 역순으로 입력하고 RSEM에서 max_parallel=2로 처리했다. STAR BAM, RSEM의 두 결과 포트, Tximport의 샘플 목록 및 count 행렬 열이 모두 두 샘플과 같은 순서/ID를 유지했다. 각 노드 출력이 존재한다. 증거: `_runs/rsem/final-pytest/test_live_three_node_connectio0/`.

최종 검사:

```bash
COMFYBIO_TEST_API_URL=http://127.0.0.1:8190 CONDA_PREFIX=/home/ydj/miniforge3/envs/bulk_rna_seq \
python -m pytest tests/test_standalone_rsem.py tests/test_comfyui_integration.py -q \
  --basetemp=_runs/rsem/final-pytest
```

16 passed, 3 failed. RSEM 검사 자체는 14 passed, 기존 전체 workflow 실행 1 failed. 통합 검사는 2 passed, 2 failed. 전체 통합 실패는 이번 도구와 별개로 미구현인 BedGraphToBigWig, RSeQCInferExperiment, Preseq 때문이다. 기존 paper_gse110004_methods.api.json을 수정 없이 제출했고 BedGraphToBigWig(node 10) missing_node_type으로 실행 전에 거부되었다. 이를 성공이나 xfail로 바꾸지 않았다. 따라서 RSEM 단독/연결 검증은 통과했지만, 요청된 전체 성공 기준은 충족하지 못했다.

추가 기존 RSEM 관련 호환 검사: 5 passed (tests/test_standalone_batch_samples.py 및 tests/test_standalone_hisat2_rsem.py에서 -k rsem). 기록: `_runs/rsem/compat-tests.log`. 최종 전체 로그: `_runs/rsem/final-tests.log`.

검증용으로 띄운 8190 ComfyUI 서버는 종료했다. 8188/8189는 사용하지 않았다.
