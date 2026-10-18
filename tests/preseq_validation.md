# Preseq lc_extrap 검증

## 변경 파일과 실행 환경

- `nodes/preseq.py`: Preseq 노드 구현. `input_bam` → `report`, STRING 경로 입출력.
- `nodes/registry.py`: preseq 모듈 등록.
- `tests/official_data.json`: 공식 예제 3개를 커밋과 SHA256으로 고정.
- `tests/test_standalone_preseq.py`: 계약, 오류, CLI 인자, 실 API 및 3회 CLI 비교.
- `tests/test_standalone_batch_samples.py`: 기존 Preseq 검사의 mock을 find_tool/run_tool 인터페이스로 갱신하고 라이브러리 종류를 명시.
- `tests/preseq_validation.md`: 이 보고서.

설치 실행 파일은 Conda `preseq/bin/preseq`, 버전은 **3.2.0**이다. [Bioconda 패키지 페이지](https://anaconda.org/bioconda/preseq)에서도 최신 버전 3.2.0을 확인했다. 기존 `engine/envs/preseq.yaml`의 버전 고정과 `DEFAULT_TOOL_ENV_MAPPINGS['preseq'] = 'preseq'`가 이미 일치하여 수정하지 않았다. Conda 환경, YAML, data/ 및 git 이력은 변경하지 않았다.

루트 `--help`, `--version`은 이 바이너리가 지원하지 않아 명령 목록과 버전을 stderr에 출력한다. 하위 명령은 `-help`를 사용한다. c_curve, lc_extrap, gc_extrap, bound_pop, pop_size 도움말을 `_runs/preseq/`에 기록했다. 요청 범위인 lc_extrap만 노드로 제공한다.

위젯 기본값은 native 도움말 그대로 extrap=1e10, step=1e6, boots=100, cval=0.95, seg_len=5000이다. seed=408, terms=100은 도구 기본값에 맡기고 extra_command로 변경할 수 있다. 도구에 스레드 옵션이 없어 threads 위젯은 제공하지 않는다. BAM/BED는 paired_end를 single 또는 paired로 선택해야 실행된다. 좌표 정렬과 중복을 보존한 입력을 사용한다. 히스토그램/관측 횟수는 라이브러리 종류 선택 없이 실행한다. 폴더는 형식에 맞는 확장자를 이름 순으로 검색하며 쉼표 목록 순서는 유지한다. 중복 sample id와 빈 경로를 거부하고 실패 시 재시도하지 않는다.

## 공식 데이터

[smithlabcode/preseq 공식 data 폴더](https://github.com/smithlabcode/preseq/tree/da535c7735b180bfbdb025f64b6c73d21589284d/data), 커밋 `da535c7735b180bfbdb025f64b6c73d21589284d`:

| manifest 키 | 공식 파일 | SHA256 |
| --- | --- | --- |
| preseq_example.bam | SRR1106616_5M_subset.bam | 29d673cc58edff089a79cfa2821b094a953a1290d24668c8306b0486ddcedf49 |
| preseq_hist.txt | SRR1301329_1M_hist.txt | 3a1e19ab7f950b911b140e5098e962913c7a95ee0c53d7dbd286678c21166355 |
| preseq_vals.txt | Shakespeare_vals.txt | f06271b0608a897b3d8ccc3de1ca592768e791b3cad399319d5b540668ecdac9 |

테스트는 fetch_official_data로 받아 SHA256을 확인한다. 캐시는 `_runs/preseq/official`에 둔다. 해당 데이터 폴더에는 기대 결과 표가 없어 동일 인자의 독립 CLI 실행을 기준 결과로 사용했다.

## 판정

지정된 ComfyUI 0.37.0을 127.0.0.1:8190, --cpu로 실행했다. 단독 API 워크플로우 4개(기본 BAM single, 기본 히스토그램, 설정을 변경한 values 및 -seed 1 -terms 50, BAM paired 및 -quick)를 제출했다. 각 경우와 연결 실행의 두 샘플에 대해 CLI를 3회 실행했다. 입력, 인자 및 실행 파일을 commands.jsonl과 대조했고 출력 경로 이외 모든 인자가 일치했다.

모든 행과 모든 수치 열을 비교했다. 항목별 CLI 반복 최대 차이 **0**, 항목별 노드와 CLI 차이 **0**, 헤더와 전체 텍스트도 일치했다. **비교에서 제외한 결과 줄: 없음.** stderr는 진단 로그로 별도 보존하며 비교 대상인 결과 표에 포함하지 않는다. 일반 실행은 4열, quick 실행은 2열임도 확인했다. 각 기본 실행은 수치 40000개, quick 실행은 20000개, 설정을 변경한 values 실행은 200개를 비교했다.

최종 검사 **84 passed**:

- tests/test_standalone_preseq.py: 23 passed (실 API 5개 포함).
- tests/test_comfyui_integration.py: 4 passed (원본 검사 유지).
- tests/test_rnaseq_nodes_comfyui_contract.py: 56 passed.
- tests/test_standalone_batch_samples.py::test_preseq_passes_seg_len_and_puts_options_before_the_bam: 1 passed.

초기 Conda pytest 실행에서는 pandas가 없어 통합 검사 중 pandas 호환성 검사만 실패했다. 지정 Python에는 pandas가 있으나 pytest가 없어, pytest와 테스트용 의존성만 `_runs/preseq/test_deps`에 설치하고 PYTHONPATH로 지정하여 최종 검사를 실행했다. Conda 및 지정 Python 환경 자체는 변경하지 않았다.

## 연결 결과와 범위 한계

`SamtoolsSort → Preseq → PreviewAny`를 API로 실행했다. 공식 BAM을 z.bam,a.bam으로 복사해 전달했고 출력 폴더, 링크 또는 경로를 실행 중 손으로 고치지 않았다. sorted BAM 두 개와 lc_extrap 표 두 개가 생성되었다. PreviewAny는 반환된 쉼표 경로 목록을 정확히 **z,a** 순서로 받았으며, 양쪽 명령 기록에서 샘플 id와 입력을 확인했다. 모든 단독/연결 /prompt 응답의 node_errors는 {}, history 상태는 success였다.

PreviewAny는 ComfyUI 코어의 경로 표시 노드이며 결과 파일을 생성하는 후속 분석 노드가 아니다. 저장소 nodes/에는 lc_extrap 결과 표를 입력받는 분석 노드가 없어, 요청된 **저장소 노드 3개로 구성한 분석 연결 기준은 충족하지 못한다**. 다른 도구를 임시 등록하거나 표를 BAM 등 다른 형식으로 오인시키지 않았다. workflows/*.json 및 *.api.json에는 Preseq 참조가 없어 수정 없이 실행해야 할 해당 워크플로우는 없다. 노드 자체와 API/CLI 일치 검증은 통과했으며, 전체 성공 기준에는 이 후속 노드 부재 한계가 남는다.

증거: `_runs/preseq/live_final/`의 prompt/submission/history JSON, commands.jsonl, CLI 결과와 stderr 및 comparison.json. 전체 검사 로그는 `_runs/preseq/tests_final.log`, 서버 로그는 `_runs/preseq/server.log`이다. 임시 서버는 검증 후 종료했다.

재현: 지정 Python에서 작업 폴더의 테스트 의존성을 PYTHONPATH로 지정하고, COMFYBIO_TEST_API_URL=http://127.0.0.1:8190 및 COMFYBIO_TEST_DATA_CACHE=<저장소>/_runs/preseq/official을 설정해 pytest를 실행한다. 테스트용 서버 시작/종료는 호출자가 관리한다. API URL을 설정하지 않으면 실 API 검사만 skip한다.
