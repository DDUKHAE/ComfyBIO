# StringTie 검증 기록

구현: `nodes/stringtie.py`의 StringTie(조립·정량, 짧은/긴/혼합 읽기), StringTieMerge(통합 GTF 병합).
StringTie는 `input_bam`을 받고 `gtf`, `gene_abund` 경로를 순서대로 반환한다.
가닥 방향은 빈 선택으로 시작하며 unstranded/rf/fr 중 명시적으로 골라야 한다.
`-e`, Ballgown은 주석을 요구한다. 기타 옵션은 extra_command로 전달하며 관리하는 입출력·모드·가닥 옵션 충돌은 거부한다.

## 실행 환경 및 자료

- Bioconda 패키지 stringtie의 최신 버전: 3.0.3.
  출처: https://bioconda.github.io/recipes/stringtie/README.html
- 설치된 실행 파일: `/home/ydj/miniforge3/envs/comfybio/bin/stringtie`, 버전 3.0.3.
  parallel_smoke 환경에서도 3.0.3을 확인했다. 런타임 기본 매핑은 실제 설치된 comfybio로 수정했다.
- Conda 환경과 engine/envs YAML은 변경하지 않았다.
- 공식 자료: https://github.com/gpertea/stringtie-testdata/tree/fdd5cc7b5ee86c9071cc2769202b323d74b7925f/tests
- short_reads.bam, long_reads.bam, mix_short.bam, mix_long.bam, mix_guides.gff 및 세 모드의 공식 기대 GTF를 사용했다.
  커밋 고정 URL과 sha256은 tests/official_data.json에 등록했으며 fetch_official_data로 다운로드·검사했다.
- 공식 실행 절차: https://github.com/gpertea/stringtie/blob/v3.0.3/run_tests.sh

## 수치 비교

모드별로 독립적으로 작성한 CLI 명령을 3회 실행하고 ComfyUI `/prompt`로 같은 인자(1스레드)의 단일 노드를 실행했다.
짧은 읽기, 긴 읽기(-L), 주석을 사용한 혼합 읽기(--mix -G)의 GTF 및 gene abundance TSV를 모두 비교했다.
GTF는 공식 기대 결과와도 비교했다. 병합은 공식 두 GTF를 입력해 같은 CLI를 3회 실행한 결과를 기준으로 삼았다.
각 항목의 허용 범위는 CLI 3회 결과의 max-min이다. 모든 수치 항목의 허용 범위와 실제 최대 차이는 **0**이었다.
좌표, 전사체·유전자 ID, 행 순서와 비수치 필드도 같았다.
commands.jsonl과 독립 CLI argv는 출력 경로만 치환한 후 동일함을 검사했다.

제외한 줄: GTF 첫 두 줄인 `# <실행 명령>`과 `# StringTie version ...`만 제외했다.
각 비교 JSON의 excluded에 원문을 남겼다. TSV 헤더와 생물학적 결과 행은 제외하지 않았다.
공식 기대 파일의 버전 주석은 3.0.1이며 설치 버전은 3.0.3이다.
최초 2스레드 실행에서는 짧은 읽기의 처리 순서와 STRG ID가 단일 스레드 공식 결과와 달랐다.
공식 결과 대조는 도구 기본값인 1스레드로 맞춰 ID를 재작성하거나 결과 행을 제외하지 않고 통과했다.

## API 연결 검증

하나의 API 그래프에서 두 분기를 실행했다.

- SamtoolsSort → StringTie → StringTie(앞 노드의 GTF를 -G로 받고 -e -B로 재정량).
- SamtoolsSort → StringTie → StringTieMerge.

두 샘플을 `z,a` 순서로 입력했다. 정렬 BAM, 조립 GTF·abundance, 재정량 GTF·abundance와 각 샘플의 Ballgown 5개 파일,
통합 merged.transcripts.gtf가 모두 생성됐다. 각 단계에서 샘플 ID와 주석의 대응을 검사했다.
병렬 반환 순서는 별도 테스트에서 확인했다. 병합 분기는 도구 목적에 따라 두 샘플을 단일 GTF로 통합한다.
모든 `/prompt` 응답의 node_errors가 비어 있고 history 상태도 success였다.
기존 workflows/*.api.json에는 StringTie를 쓰는 워크플로우가 없었다.

## 결과 및 재현

- `tests/test_standalone_stringtie.py` 및 기존 배치 테스트의 StringTie 항목: **24 passed**.
- RNA-seq 계약 테스트 중 StringTie 항목과 기존 배치 테스트: **4 passed**, 53 deselected.
- 수정하지 않은 `tests/test_comfyui_integration.py`: **2 passed, 2 failed**.
  실패 원인은 이 저장소에 없는 기존 BedtoolsGenomeCoverage, BedGraphToBigWig, RSeQCInferExperiment, Preseq 노드다.
  등록 무결성과 기존 논문 workflow 무결성 검사가 실패했다. 해당 검사를 완화하거나 대체 클래스를 등록하지 않았다.
  따라서 StringTie 실행·비교는 성공했지만, 요청된 전체 통합 테스트 통과 조건은 달성하지 못했다.

증거: `_runs/stringtie/final_tests.log`, `contracts.log`, `integration.log`, `comparison_summary.json`,
`final/` 아래 prompt·submission·history JSON, native argv·stderr, commands.jsonl 및 항목별 비교 JSON.
서버는 지정된 Python으로 127.0.0.1:8190, --cpu를 사용해 실행했고 검증 후 종료했다.

재현 시 ComfyUI 서버를 실행한 뒤 저장소에서 다음을 실행한다.

```bash
COMFYBIO_TOOL_PATH=/home/ydj/miniforge3/envs/comfybio/bin:/home/ydj/miniforge3/envs/bulk_rna_seq/bin \
COMFYBIO_TEST_API_URL=http://127.0.0.1:8190 \
python -m pytest tests/test_standalone_stringtie.py \
  tests/test_standalone_batch_samples.py::test_stringtie_star_bams_get_separate_outputs \
  -q --basetemp=_runs/stringtie/recheck
```

변경 파일: nodes/stringtie.py, nodes/registry.py, engine/src/bioflow/runtime/command_runner.py,
tests/test_standalone_stringtie.py, tests/test_standalone_batch_samples.py, tests/official_data.json, 이 문서.
