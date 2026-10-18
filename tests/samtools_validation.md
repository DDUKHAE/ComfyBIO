SAMtools 검증 (2026-10-18)

변경 파일: nodes/samtools.py, nodes/registry.py, tests/test_standalone_samtools.py,
tests/official_data.json, tests/samtools_validation.md.

도구: bioconda samtools 1.24 / HTSlib 1.24, Conda 환경 bulk_rna_seq.
최신 패키지 확인: https://bioconda.github.io/recipes/samtools/README.html
기존 DEFAULT_TOOL_ENV_MAPPINGS의 samtools → bulk_rna_seq 매핑을 사용했다.
설치, Conda 환경, engine/envs YAML, data/ 입력, 기존 워크플로우는 변경하지 않았다.
실행 파일 경로, 버전과 전체/하위 명령 도움말은 _runs/samtools/help/에 보관했다.

노드: SamtoolsSort(sorted_bam), SamtoolsMarkdup(marked_bam),
SamtoolsView(filtered_bam). 모든 출력은 STRING 경로다.
기존 워크플로우의 SamtoolsView 입력 키와 filtered_bam 포트를 유지했다.
SAMtools 기본값에 맞춰 threads=0(추가 작업 스레드 수), MAPQ/flags=0,
sort 메모리=768M, 좌표 정렬, 중복 제거=False, markdup mode=t를 사용한다.
후속 노드가 읽을 수 있도록 기본 출력은 BAM이며 SAM 선택 시 헤더를 포함한다.
추가 CLI 옵션은 extra_command로 전달한다. 출력 경로/형식 변경, count 등
정상 alignment 파일 출력을 대체하는 옵션은 포트 및 위젯을 사용하도록 오류를 낸다.
markdup의 prepare_mates 기본값은 False다. 사용자가 True로 지정하면
name sort → fixmate -m → coordinate sort를 명시적으로 실행하고 명령을 모두 기록한다.
mate 태그가 없는 입력을 기본 설정으로 실행하면 재시도 없이 준비 옵션을 안내한다.

공식 데이터:
https://github.com/samtools/samtools/tree/dc71c7274044d1050ccb64901731373ec7e915b6/test/markdup
5_markdup.sam, 5_markdup.expected.sam, 4_missing_ms.sam을
samtools_markdup.sam, samtools_markdup_expected.sam, samtools_missing_ms.sam으로 등록했다.
주소와 SHA256은 tests/official_data.json에 고정했고 fetch_official_data로 받았다.
BWA 연결에는 같은 manifest에 이미 고정된 Bowtie2 공식 example의
lambda_virus.fa, reads_1.fq를 사용했다(커밋 0c6a1c75e047ad8bf70c178fa3cb1528fba6adc2).

실행: 127.0.0.1:8190의 임시 CPU ComfyUI 서버에 /prompt로 제출했다.
각 노드 단독 실행: 정렬(BAM/SAM), 필터(BAM/SAM/CRAM), expression extra_command,
markdup 기본/제거/mode=s/optical/명시적 mate 준비의 10가지 설정.
각 설정은 같은 입력과 인자 및 threads=2로 독립적으로 구성한 CLI를 3회 실행했다.
BAM/CRAM은 SAM으로 디코딩해서 모든 헤더와 alignment 필드를 순서대로 비교했다.
비교 제외 줄은 실행 경로를 포함하는 SAM @PG 명령 이력뿐이다.
압축 바이너리 자체는 비교하지 않았다.
모든 반복 간 최대 차이=0, 따라서 허용 범위=0. API 출력 차이도 모두 0이다.
기본 markdup은 공식 expected SAM과도 동일하고 duplicate flag가 실제 생성됨을 확인했다.
commands.jsonl과 독립 CLI argv는 출력 디렉터리 치환 후 일치했다.
설정별 comparison.json 및 실제 argv/응답/history는 _runs/samtools/pytest_final/에 남겼다.

연결 확인: 두 샘플 z,a를 순서대로 전달했다.
- SamtoolsView → SamtoolsSort → SamtoolsMarkdup
- SamtoolsSort → SamtoolsMarkdup → SamtoolsView
- SamtoolsMarkdup → SamtoolsView → SamtoolsSort
- BwaMem2Align → SamtoolsSort → SamtoolsView (BwaMem2Index는 별도 API 실행)
모든 제출의 node_errors={} 및 history success를 확인했다.
각 단계의 모든 출력 파일 존재와 z,a 순서 및 ID를 확인했다.
max_parallel=2의 반환 순서 보존도 별도 확인했다.
폴더 확장, 쉼표 목록, 빈 입력/없는 경로, 중복 ID, 도구 누락,
프로세스 실패/출력 누락 및 mate 태그 오류도 검증했다.

결과: tests/test_standalone_samtools.py는 29 passed, 1 xfailed.
SAMtools 대상 tests/test_rnaseq_nodes_comfyui_contract.py는 3 passed.
요구된 tests/test_comfyui_integration.py는 수정 없이 실행해 2 passed, 2 failed.
실패 원인은 다른 미구현 클래스 12개(BedGraphToBigWig, BedtoolsGenomeCoverage,
DESeq2, KallistoQuant, Preseq, RSEMCalculateExpression, RSEMPrepareReference,
RSeQCInferExperiment, SalmonIndex, SalmonQuantReads, StringTie, Tximport)다.
기존 workflows/paper_gse110004_methods.api.json도 수정 없이 /prompt로 제출했으나
RSEMPrepareReference 누락으로 실행 전에 거부되어 해당 검증은 xfail로 명시했다.
전체 통합 통과를 위해 다른 도구의 구현을 대체하거나 테스트 조건을 완화하지 않았다.
SAMtools 자체 구현/일치성/연결은 통과했지만 전체 성공 기준은 아직 미충족이다.
통합 로그: _runs/samtools/integration.txt.
