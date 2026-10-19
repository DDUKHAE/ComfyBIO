BedGraphToBigWig 검증 (2026-10-18)

- 구현: `nodes/ucsc_tools.py`, 등록: `nodes/registry.py`.
- 테스트: `tests/test_standalone_ucsc_tools.py`, 자료 등록: `tests/official_data.json`.
- 설치와 Conda/YAML 변경 없음. 기존 `bedGraphToBigWig -> bulk_rna_seq` 매핑을 유지했다.
- 실행 파일: `/home/ydj/miniforge3/envs/bulk_rna_seq/bin/bedGraphToBigWig`.
  설치 바이너리의 표시 버전은 `2.10`, BBI 형식 버전은 `4`다.
  Bioconda 최신 패키지와 기존 YAML 고정 버전은 `ucsc-bedgraphtobigwig=482`다.
  외부 Conda 패키지 메타데이터 파일은 열지 않았다.
  https://bioconda.github.io/recipes/ucsc-bedgraphtobigwig/README.html
- `--help`는 지원하지 않는다(exit 255). 인자 없이 실행해 전체 도움말을 확인했다.
  하위 명령과 스레드 옵션은 없으며, 드물게 사용하는 CLI 옵션은 `extra_command`로 전달한다.
  Kent 정수 옵션은 `-blockSize=128`처럼 등호가 필요하다.

자료와 비교

UCSC 공식 kent 저장소 commit `9e67777663e591706abadf49bfd1c7f96ce7900a`의
`src/utils/bigWigCat/tests/expected/testBedGraph.bedGraph`, `tests/input/test.sizes`를
`fetch_official_data`로 받았다. URL과 SHA256은 manifest에 고정했다.
연결 검증은 manifest의 공식 arq5x/bedtools2 genomecov 테스트 SAM인
`three_blocks.sam`, `two_blocks.sam`을 사용했다. samtools로 BAM을 만들고,
SAM의 @SQ에서 염색체 이름과 길이를 그대로 추출하여 STAR 형식의
`chrNameLength.txt`를 준비했다. 원본 입력은 수정하지 않았다.

각 사례에서 독립적으로 구성한 CLI 명령을 3회 실행하고 BigWig 전체 바이트를
비교했다. 기본 옵션, `-unc -blockSize=128 -itemsPerSlot=64`, 연결 샘플 2개
모두 반복 간 차이가 0이며 API 출력도 동일하다. 허용 범위는 0, 제외한 줄은 없다.
commands.jsonl의 argv는 출력 경로를 제외하고 기준 CLI argv와 일치한다.

ComfyUI 0.37.0을 CPU/127.0.0.1:8190에서 실행했다.
단독 노드 workflow 2개와 `BedtoolsGenomeCoverage -> BedGraphToBigWig -> PreviewAny`
연결 workflow는 `/prompt`의 node_errors가 비었고 성공했다. 기대한 BedGraph와
BigWig 파일이 모두 생성되었으며 PreviewAny의 실제 출력 경로 순서가 `z,a`였다.
샘플 수 2, 순서와 ID가 유지되었다. 저장소에 BigWig를 읽는 분석 노드가 없어
후단은 기존 논문 workflow와 같은 ComfyUI core PreviewAny를 사용했다.
요청한 ‘저장소 분석 노드 3개’ 연결 조건은 이 이유로 충족하지 못했다.

판정과 제한

최종 실행: `_runs/ucsc_tools/verified_tests.log`: **14 passed, 3 failed**.
대상 자체의 계약/오류/API/연결 검사는 **12 passed**다. 나머지 실패는 다음과 같다.

1. 원본 paper workflow: `data/nf_core_rnaseq`가 허용된 작업 폴더 밖의 다른
   사본을 가리키는 심볼릭 링크다. 최초 원본 제출은 node_errors 없이 실행되기
   시작했으나 링크를 확인한 뒤 서버 및 하위 프로세스를 중단했다. 완료 결과로
   인정하지 않는다. 최종 테스트는 입력 경로를 먼저 확인해 명시적으로 실패한다.
   workflow와 data는 수정하지 않았다.
2. 통합 등록 검사: 기존 미구현 `Preseq`, `RSeQCInferExperiment` 때문에 실패한다.
3. 최종 pytest 실행에 사용한 기존 `gromacs_web` 환경에는 pandas가 없어 기존
   pandas compatibility 검사가 실패한다. 환경을 변경하지 않았다.

처음 기본 테스트 실행에서는 통합 검사가 **3 passed, 1 failed**였으며 실패는
위 두 미구현 클래스였다(`_runs/ucsc_tools/unit.log`). 지정된 ComfyUI Python에는
pytest가 없어 최종 검사는 pytest가 이미 있는 Conda 실행 파일로 실행했다.
따라서 대상 변환은 검증됐지만 전체 성공 기준 달성으로 판정하지 않는다.
테스트를 완화하거나 누락된 클래스를 임시 등록하지 않았다.

최종 실행 명령:

```bash
CONDA_PREFIX=/home/ydj/miniforge3 PYTHONPATH=engine/src \
COMFYBIO_TEST_API_URL=http://127.0.0.1:8190 \
/home/ydj/miniforge3/envs/gromacs_web/bin/python -m pytest \
  tests/test_standalone_ucsc_tools.py tests/test_comfyui_integration.py -q \
  --basetemp=_runs/ucsc_tools/verified
```

증거: `_runs/ucsc_tools/verified/` 아래 prompt/submission/history,
comparison.json, commands.jsonl 및 connection.json. 서버는 검증 후 종료했다.
