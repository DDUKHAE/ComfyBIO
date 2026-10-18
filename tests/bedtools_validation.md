# BEDTools genomecov 검증

판정: **노드 자체의 CLI/API 일치 검증 통과. 전체 성공 기준은 미충족.**
저장소에 BedGraphToBigWig, RSeQCInferExperiment, Preseq 클래스가 없어 원본 논문 워크플로우와 전체 통합 검사를 통과하지 못한다.

## 구현과 환경

- `nodes/bedtools.py`: `BedtoolsGenomeCoverage`, 출력 순서 `fwd_bedgraph`, `rev_bedgraph` 유지.
- `nodes/registry.py`: bedtools 모듈 등록.
- `tests/test_standalone_bedtools.py`: 계약, 오류 처리, 공식 자료의 CLI 3회/API 비교, 연결, 원본 워크플로우 제출 검사.
- `tests/test_standalone_batch_samples.py`: 기존 BEDTools 검사를 경로 포트와 find_tool/run_tool 규격에 맞춤. 샘플 수, 가닥 음수화, id별 배율 검사 유지.
- `tests/official_data.json`: 공식 자료 5개를 commit과 SHA256으로 등록.
- 설치 실행 파일: `<CONDA>/envs/bulk_rna_seq/bin/bedtools`, 버전 **2.31.1**. samtools도 같은 환경의 실행 파일 사용.
- 기존 `DEFAULT_TOOL_ENV_MAPPINGS['bedtools'] = 'bulk_rna_seq'`가 있어 매핑 수정 불필요. Conda 및 환경 YAML 변경 없음.
- Bioconda 최신 버전 확인: https://bioconda.github.io/recipes/bedtools/README.html (2.31.1).
- 전체 도움말 및 genomecov 도움말: `_runs/bedtools/help.txt`, `genomecov_help.txt`.

입력: BAM/CRAM 또는 BED/BED12/GFF/GTF/VCF 파일·폴더·쉼표 목록.
텍스트 구간 입력은 genome_file로 염색체 길이 파일을 받는다.
배율은 파일 경로로만 받으며 `sample_id<TAB>factor` 형식은 id로 대응하고, 한 줄 한 값 형식은 입력 순서로 대응한다. 생략하면 도구 기본 배율 1.
도구 기본 histogram 대신 후속 연결에 필요한 BedGraph를 출력한다. split_blocks, paired_fragments, include_zero는 기본 false이며 논문 설정을 기본값으로 넣지 않았다.
가닥은 strand를 명시하거나 split_strands를 켜야 한다. 음수화는 선택한 가닥의 CLI -scale에 부호를 적용한다.
추가 옵션은 shlex로 분리하여 CLI에 전달한다. 포트 경로, 가닥, 출력 형식 변경 옵션과 BigWig 변환을 막는 trackline은 거부한다.
genomecov에는 스레드 옵션이 없으며 CLI/API 모두 단일 스레드다. max_parallel은 샘플 간 병렬 처리다.

## 자료와 비교

공식 저장소 https://github.com/arq5x/bedtools2 의 commit
`705ccfdf2c9a77d71560c8adcece0663c2f5e18e`, `test/genomecov/`:
`three_blocks.sam`, `two_blocks.sam`, `pair-chip.sam`, `genome.txt`, `y.bed`.
다운로드는 `fetch_official_data`로 SHA256을 확인했다. SAM은 samtools view -b로 BAM으로 변환했다.
기대 출력은 같은 commit의 `test-genomecov.sh` t2, t3, t12, t14에 있는 값을 그대로 검증했다.

검증 모드: split blocks, zero 포함, paired fragments, -du를 사용한 양 가닥과 + 음수화, BED+genome 입력.
각 모드와 연결 검증의 각 샘플/가닥에 대해 동일 인자로 독립 CLI를 3회 실행했다.
노드의 commands.jsonl과 CLI argv도 일치함을 확인했다.
각 BedGraph 행의 염색체·시작·끝 좌표가 정확히 일치하고 coverage 값 차이가 반복 간 최대 차이 이하인지 검사했다.

**총 10개 비교, 17개 행: 최대 허용 범위 0, 최대 관측 차이 0. 제외한 줄 없음.**
`_runs/bedtools/verified_pytest/**/*.comparison.json`에 항목별 수치 기록.
각 단일 노드 prompt는 `/prompt`의 `node_errors == {}`, history success, 기대 출력 파일 존재를 확인했다.
가닥에 해당하는 정렬이 없을 때 빈 BedGraph는 정상 출력이며, 출력하지 않는 포트는 샘플 수에 맞는 빈 자리로 반환한다.

## 연결 및 전체 검사

`SamtoolsSort → BedtoolsGenomeCoverage → PreviewAny`를 양 가닥 각각 연결했다.
두 샘플을 `z,a` 순서로 입력하고 max_parallel=2로 실행했다.
정렬 BAM과 양 가닥 BedGraph의 id 및 순서가 유지되며, PreviewAny가 받은 쉼표 경로 문자열도 정확히 일치한다.
배율 파일은 반대 순서 `a,z`로 제공하여 이름 대응을 검증했다.
모든 분석 출력 파일을 확인했고 node_errors는 비어 있었다.
PreviewAny는 ComfyUI core 경로 미리보기이므로 **저장소 후속 분석 노드와의 연결을 대체하지 않는다**.
BedGraph를 읽는 저장소 분석 노드 BedGraphToBigWig가 없어 요청된 세 저장소 노드 연결 검증은 미완료다.

수정하지 않은 `paper_gse110004_methods.api.json`을 제출한 결과:
HTTP 400, `missing_node_type: BedGraphToBigWig`, node 10.
응답의 빈 node_errors만으로 성공 판정하지 않았다. 뒤 노드 출력도 생성되지 않았다.
증거: `_runs/bedtools/verified_pytest/test_live_unmodified_paper_wor0/paper_submission.json`.

- standalone BEDTools: **23 passed, 1 failed** (원본 workflow의 누락 노드).
- 수정하지 않은 `tests/test_comfyui_integration.py`: **2 passed, 2 failed** (위 세 클래스 미등록).
- batch/공통 계약 중 BEDTools 검사: **6 passed**.
- 통합 로그: `_runs/bedtools/verified_pytest.log`, 계약 로그: `_runs/bedtools/contracts.log`.

실행 명령 (저장소에서):

```bash
COMFYBIO_TOOL_PATH=<CONDA>/envs/bulk_rna_seq/bin \
COMFYBIO_TEST_API_URL=http://127.0.0.1:8190 \
python -m pytest tests/test_standalone_bedtools.py tests/test_comfyui_integration.py \
  -q --basetemp=_runs/bedtools/verified_pytest
```

검증 서버는 127.0.0.1:8190에서 CPU 모드로 실행했으며 검증 후 종료했다.
