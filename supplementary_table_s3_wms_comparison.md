# 보충표 S3. 주요 생물정보학 WMS와의 기능 및 구조 비교

인용은 본문의 참고문헌을 따른다.

| 비교 항목 | Nextflow (Di Tommaso et al., 2017) | Galaxy (Galaxy Community, 2024) | Toil (Vivian et al., 2017) | Snakemake (Köster and Rahmann, 2012) | Bpipe (Sadedin et al., 2012) | KNIME (Berthold et al., 2009; Fillbrunn et al., 2017) | BioDepot-workflow-builder (Hung et al., 2019) | **ComfyBIO (본 연구)** |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **플랫폼 및 기반 언어 [a]** | Groovy / JVM | Python | Python | Python | Groovy / JVM | Java / Eclipse | Python (PyQt5, Orange 기반) / Docker | **Python (ComfyUI 기반)** |
| **워크플로우 기술 방식 [b]** | DSL 스크립트 | 웹 폼 / 그래픽 파이프라인 | Python 스크립트 / CWL | Python 확장 문법 (Snakefile) | Groovy 기반 DSL | 그래픽 노드 워크플로우 (DAG) | 그래픽 위젯 연결 (DAG) | **노드 그래프 (Visual DAG)** |
| **외부 도구 직접 실행 [c]** | 지원 (셸 프로세스) | 지원 (백엔드 워커) | 지원 (배치/컨테이너) | 지원 (BASH) | 지원 (BASH) | 지원 (Generic KNIME Nodes, CTD 기반) | 지원 (Docker 컨테이너) | **지원 (Conda 격리 서브프로세스)** |
| **신규 도구 추가 시 래퍼 정의 [d]** | 선택 | 필수 (XML) | 선택 | 선택 | 불필요 | 필수 (Java 노드 클래스 또는 CTD XML) | 필수 (폼 기반 위젯 정의, JSON) | **필수 (Python 노드 클래스)** |
| **GUI [e]** | CLI 중심 (외부 웹 UI Seqera Platform / nf-core launch 제공) | 지원 (공개·로컬 웹 UI) | 미지원 | CLI 중심 (외부 모니터 Panoptes / 리포트 UI 제공) | 미지원 | 지원 (데스크톱 워크벤치) | 지원 (noVNC로 브라우저에 표시) | **지원 (웹 캔버스, 노드 상태 배지·MultiQC 요약·파일 인스펙터 포함)** |
| **대화형 DAG 조작 [f]** | 정적 렌더링 (웹 실행 폼) | 지원 | 정적 렌더링 | 정적 출력 (Graphviz) | 정적 렌더링 | 지원 (드래그 앤 드롭, 노드 대화상자) | 지원 (드래그 앤 드롭, 위젯 파라미터 폼) | **지원 (시각 그래프 연결 및 노드 위젯 파라미터 조작)** |
| **태스크 병렬 실행** | 지원 (채널 병렬) | 지원 (백엔드 큐) | 지원 (분산) | 지원 (멀티코어) | 지원 (단계별 스레드) | 지원 (실행 가능한 노드를 병렬 스레드에 분배) | 컨테이너 안 래퍼 스크립트로 구현 (2019년 기준) | **부분 지원 (배치 노드 안 샘플 단위 동시 실행, `max_parallel`)** |
| **소프트웨어 환경 격리 [g]** | Docker / Singularity / Conda | Tool Shed / Conda | Docker / Singularity | Conda / Docker / Apptainer | 수동 구성 | Docker (Generic KNIME Nodes 실행기) | Docker (명시적 버전 태그) | **53종 워크플로우·도메인별 Conda YAML 명세 (`engine/envs/*.yaml` 첫 실행 자동 생성 + `.condarc` / `CONDA_ENVS_PATH` 탐색)** |
| **캐시와 재실행 제어 [h]** | 체크섬 기반 resume | Job Cache / 히스토리 | Job store 복원 | 타임스탬프 / 체크섬 | 출력 타임스탬프 | 노드별 결과 저장, 리셋 시 하위 노드도 리셋 | — | **하이브리드 내용 해시 (`IS_CHANGED` + `.comfybio_cache.json`: SHA-256 / 샘플링 해시 + 출력 매니페스트 검증)** |
| **워크플로우 이식성** | Nextflow DSL / 컨테이너 | Galaxy 형식 / CWL | CWL / WDL | Snakefile / CWL | Bpipe DSL | .knwf 파일 | Bwb 형식 (XML·JSON 디렉터리) / 셸 스크립트 내보내기 | **ComfyUI JSON (이식 가능 그래프 파일; ComfyUI 워크플로우 내장 PNG 내보내기 선택 지원)** |
| **실행 기록 [i]** | .nextflow 로그 | 데이터셋 히스토리 | Job store 메타데이터 | Snakemake 메타데이터 | Bpipe 로그 | knime.log | 위젯 콘솔, Docker 명령 스크립트 (테스트 모드) | **노드별 실행 명령과 실행 파일 경로(`commands.jsonl`), ComfyUI 실행 이력** |
| **주요 운용 환경 [j]** | HPC / 클라우드 | 웹 서버 / 클라우드 | 클라우드 | HPC / 워크스테이션 | 단일 서버 / HPC | 데스크톱 / 서버 (KNIME Server) | 로컬 / 원격 서버 / 클라우드 | **개인 워크스테이션 / 단일 서버** |

> **각주**: [a] 구현 언어와 런타임. [b] 워크플로우를 정의하는 주된 방식. [c] 외부 명령행 도구를 프로세스 수준에서 호출하는 방식. [d] 새 도구를 쓰기 위해 인터페이스 정의 파일을 미리 작성해야 하는지 여부. [e] 파이프라인을 조작·실행하는 그래픽 인터페이스 내장 여부. [f] 그래픽 캔버스에서 노드 연결과 파라미터를 대화형으로 바꿀 수 있는 수준. [g] 도구 간 버전 충돌을 막는 환경 격리 기술. [h] 입력과 파라미터 변경을 감지해 이미 계산한 단계의 재실행을 생략하는 방식. [i] 실행 명령, 환경, 입출력 기록. [j] 주로 대상으로 하는 계산 환경. KNIME과 BioDepot-workflow-builder 열은 인용 논문과 KNIME Analytics Platform User Guide(2023-12, https://docs.knime.com)에 근거하며, 이들 자료에서 확인할 수 없는 항목은 —로 표시하였다.
