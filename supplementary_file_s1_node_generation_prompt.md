사용법: ComfyBIO 저장소에서 명령을 실행할 수 있는 코딩 에이전트에게 이 프롬프트 전체를 붙여 넣거나 이 파일을 첨부하고, 맨 아래 `만들 도구:` 줄에 도구 이름만 적어 보냅니다. 본 연구의 24개 노드는 도메인 환경 세 개를 함께 쓰지만, 이 프롬프트로 새로 만드는 노드는 노드마다 환경 명세를 따로 둡니다(1단계).

---

작업의 목표는 ComfyUI에서 사용가능한 생물정보학 분석 도구를 ComfyBIO custom node로 구현하는 것입니다. 맨 아래에 적힌 도구 하나를 대상으로, 다음 순서에 맞추어 작업을 진행하세요. 사용자에게 추가 정보를 묻지 말고, 필요한 정보는 직접 찾아 확인하세요.

### 작업 순서

1. **도구 확인과 환경 명세.** bioconda에서 도구의 패키지 이름과 최신 버전을 확인합니다. 이 노드만 쓰는 환경 명세 `engine/envs/<tool>.yaml`을 만듭니다(`name: <tool>`, 채널은 conda-forge와 bioconda, 도구 버전 고정). 기존 환경의 yaml에는 도구를 추가하지 않습니다. `engine/src/bioflow/runtime/command_runner.py`의 `DEFAULT_TOOL_ENV_MAPPINGS`에 노드가 부르는 실행 파일마다 `"<실행 파일>": "<tool>"`을 추가합니다. 실행 파일이 이미 목록에 있으면 그 환경을 그대로 쓰고, 새 yaml을 만들거나 기존 항목을 바꾸지 않습니다. 환경은 노드를 처음 실행할 때 이 명세로 자동 생성됩니다. 2단계에서 도움말을 보려면 `conda env create -f engine/envs/<tool>.yaml`로 미리 만듭니다.
2. **명령어 확인.** `<tool> --help`와 하위 명령의 도움말을 실행해 도구의 전체 명령어를 확인하고, 노드로 감쌀 명령을 정합니다. 하위 명령이 여럿이면 자주 쓰는 명령마다 노드를 하나씩 만듭니다.
3. **위젯 선택.** 도구의 명령어 중 파라미터 설정을 많이 진행하는 명령어는 위젯으로 추가하며, 그 외의 명령어는 `extra_command`를 통하여 기존 cli환경에서 사용하는 명령어와 동일하게 사용할 수 있게 합니다. `extra_command`는 노드의 마지막 입력으로 두어 화면에서 가장 아래에 오게 합니다. 위젯의 기본값은 도구 자체의 기본값을 따르며, 특정 논문의 설정을 기본값으로 넣지 않습니다. 가닥 방향처럼 자료에 따라 결과가 달라지는 옵션은 기본값을 두지 않고, 값을 지정하지 않으면 어떤 값을 골라야 하는지 알려주는 오류를 냅니다. 도구의 기본 출력 형식을 다음 노드가 읽을 수 없으면(예: `samtools view`의 헤더 없는 SAM) 출력 형식 기본값은 다음 노드가 읽는 형식(예: BAM)으로 둡니다.
4. **노드 작성.** 아래 "입출력 규칙"과 "노드 규격"에 따라 `nodes/<tool>.py` 파일 하나를 작성합니다. 같은 폴더의 기존 노드(예: `fastp.py`, `salmon.py`)를 참고해 형식을 맞춥니다. 먼저 `workflows/*.json`과 `tests/`에서 이 도구의 노드 클래스 이름을 찾습니다. 있으면 그 클래스 이름, 입력 키, 출력 포트 이름과 순서를 그대로 쓰고, 앞뒤 노드가 이 노드에 넘기는 값과 이 노드에서 받는 값의 형태를 확인합니다.
5. **등록.** `nodes/registry.py`의 `_MODULES` 목록에 새 파일 이름(`<tool>`, 확장자 제외)을 추가합니다. `pytest tests/test_comfyui_integration.py`가 통과해야 합니다.
6. **검증.** 아래 "성공 기준"에 따라 노드를 검증하고, 검증 코드를 `tests/test_standalone_<tool>.py`로 남깁니다. 테스트 데이터는 `tests/official_data.json`에 커밋이 고정된 주소와 sha256으로 등록하고 `tests/official_data.py`의 `fetch_official_data`로 받습니다.
7. **보고.** 작업을 마치면 다음을 짧게 보고합니다: 만들거나 고친 파일, 도구 버전과 Conda 환경, 테스트 데이터 출처, 허용 범위, 판정 결과, 비교에서 제외한 줄, 연결 확인에 쓴 앞뒤 노드와 그 결과.

### 입출력 규칙

노드는 앞 노드의 출력을 그대로 받아 실행되어야 합니다. 이를 위해 모든 노드가 다음 규칙을 따릅니다.

- **타입.** 모든 입력 포트와 출력 포트는 `STRING` 하나로 고정합니다. 포트에 담기는 값은 파일 경로 또는 폴더 경로뿐입니다. 숫자, 표, 이미지 같은 값을 포트로 넘기지 않고, 필요하면 파일로 써서 그 경로를 넘깁니다. 파일 내용을 메모리에 읽어 넘기지 않습니다.
- **입력 형식 검사.** 각 입력 포트는 도구가 요구하는 형식의 파일만 받습니다. 포트 타입은 바꾸지 않고 그대로 파일 경로를 담은 `STRING`으로 두며, 파일 이름의 확장자로 형식을 확인합니다(예: FASTQ 포트는 `.fastq`, `.fq`, `.fastq.gz`, `.fq.gz`). 압축 확장자(`.gz`, `.bz2`)가 붙으면 그 앞의 확장자까지 봅니다. 확장자가 맞지 않으면 실행 전에 포트 이름, 받은 파일, 받을 수 있는 확장자를 담아 오류를 냅니다. 폴더를 받았을 때 고르는 파일도 같은 확장자 목록을 씁니다.
- **여러 샘플.** 샘플이 여럿이면 경로를 쉼표(`,`)로 이어 하나의 문자열로 넘깁니다. 순서는 입력 순서를 그대로 지킵니다. 한 노드의 출력 포트들은 모두 같은 샘플 수와 같은 순서를 가지며, 어떤 샘플에 해당 출력이 없으면(예: single-end의 read2) 그 자리를 빈 문자열로 둡니다.
- **입력 형태.** 입력 포트는 파일 경로, 폴더 경로, 쉼표로 이은 경로 목록을 모두 받습니다. 폴더를 받으면 그 안에서 이 노드가 읽는 확장자의 파일을 이름 순으로 찾습니다. 인덱스나 참조 폴더를 받으면 그 안에서 필요한 파일(예: STAR 인덱스의 `chrNameLength.txt`)을 찾습니다. 숫자 목록처럼 값이 필요한 입력(예: 샘플별 scale factor)은 값을 담은 파일의 경로를 받아 노드가 그 파일을 읽습니다. 경로가 없거나 비어 있으면 포트 이름과 경로를 담아 오류를 냅니다.
- **샘플 id.** 첫 입력(FASTQ 등)의 샘플 id는 `discover_samples`가 정합니다. 노드가 만드는 샘플별 출력은 `<sample_id>.<내용>.<확장자>`(예: `SRR6357070.filtered.bam`, `SRR6357070.genes.results`)로 이름 짓습니다. 도구가 출력 파일 이름을 바꿀 수 없으면 `<출력 폴더>/<sample_id>/` 폴더에 씁니다. 받는 노드는 파일 이름의 첫 `.` 앞부분을 샘플 id로 쓰고, 도구가 정한 고정 이름의 파일이면 상위 폴더 이름을 씁니다. 따라서 샘플 id에는 `.`을 넣지 않습니다.
- **여러 샘플을 합친 출력.** 행렬처럼 여러 샘플을 합친 출력(예: count 행렬)은 파일 하나로 내고, 열 이름은 샘플 id를 그대로 씁니다. 다음 노드가 샘플 정보 파일과 샘플 id로 열을 맞출 수 있어야 합니다.
- **폴더 출력.** 인덱스나 참조처럼 파일 여러 개가 한 묶음인 출력은 그 폴더 경로를 넘깁니다. 도구가 접두사(prefix)를 요구하면 받는 노드가 폴더 안에서 접두사를 찾습니다.
- **포트 이름.** 포트 이름은 담긴 내용으로 짓습니다(예: `bam`, `transcriptome_bam`, `fwd_bedgraph`). 저장소의 다른 노드가 같은 내용을 주고받는 포트를 이미 갖고 있으면 그 이름을 그대로 씁니다.

### 노드 규격 (보충 그림 S1A)

```python
"""<노드가 하는 일 한 줄>

Python packages: none
External binary: <bioconda 패키지 이름>
"""

import shlex
from pathlib import Path

try:
    from .common import check_input_format, discover_samples, find_tool, record_command, run_per_sample, run_tool
except ImportError:
    from nodes.common import check_input_format, discover_samples, find_tool, record_command, run_per_sample, run_tool


class ToolName:
    OUTPUT_NODE = True
    CATEGORY = "ComfyBIO/<module>"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING",)          # 출력 포트: 파일 경로
    RETURN_NAMES = ("<output>",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                # 입력 파일 경로. 모든 파일 입출력은 경로를 담은 STRING이며, 파일을 메모리에 읽지 않음
                "<input>": ("STRING", {"default": ""}),
            },
            "optional": {
                # 자주 쓰는 파라미터 위젯(INT/FLOAT는 min, max 지정), read_2처럼 선택적으로 입력되는 파일
                "<option>": ("<type>", {"default": "<도구 기본값>"}),
                "threads": ("INT", {"default": 1, "min": 1, "max": 256}),
                "max_parallel": ("INT", {"default": 1, "min": 1, "max": 64}),  # 샘플마다 실행하는 도구만
                "extra_command": ("STRING", {"default": "", "multiline": True}),  # 항상 마지막 입력
            },
        }

    def run(self, <input>, <option>=..., threads=1, extra_command="", max_parallel=1, output_dir=""):
        check_input_format(<input>, "<input>", (".<ext>", ".<ext>.gz"))  # 확장자 검사, 도구 실행 전
        samples = discover_samples(<input>)            # 파일, 디렉터리, 쉼표로 구분한 목록
        executable = find_tool("<tool>")               # COMFYBIO_TOOL_PATH, Conda 환경, PATH 순서
        if executable is None:
            raise RuntimeError("<tool> executable not found; install bioconda package <pkg>")
        out = <이 노드의 출력 디렉터리>                # output_dir 또는 ComfyUI output/<노드 이름>

        def one(sample):
            argv = [executable, <options>, <threads flag>] + shlex.split(extra_command)
            record_command(out, argv)                  # commands.jsonl에 실행 명령과 실행 파일 경로 기록
            proc = run_tool(argv)                      # 인자 목록으로 실행, 셸을 거치지 않음
            if proc.returncode != 0:
                raise RuntimeError(f"<tool> failed (exit {proc.returncode}) for {sample}: {proc.stderr}")
            return <이 샘플의 출력 경로>               # 파일 이름에 샘플 id를 넣어 덮어쓰기 방지

        results = run_per_sample(one, samples, max_parallel)  # 입력 순서 유지
        return (",".join(results),)


NODE_CLASS_MAPPINGS = {"ToolName": ToolName}
NODE_DISPLAY_NAME_MAPPINGS = {"ToolName": "<tool>: <하는 일>"}
```

규격을 지킬 때 다음을 따릅니다.

- 도구는 `find_tool`로 찾고 `run_tool`로 실행합니다. `shutil.which`, `subprocess.run`, `shell=True`를 직접 쓰지 않습니다. `run_tool`은 도구가 설치된 Conda 환경의 `bin`을 PATH 맨 앞에 두어, 도구가 내부에서 부르는 프로그램도 같은 환경에서 찾게 합니다.
- 도구가 설치되지 않았으면 설치할 bioconda 패키지 이름을 담아 오류를 냅니다.
- 실행 전에 `record_command`로 명령을 기록합니다.
- 출력 파일 이름에는 샘플 id를 넣고, 실행 후 기대한 출력 파일이 있는지 확인해 없으면 오류를 냅니다.
- 오류를 잡아 다른 설정으로 재시도하지 않습니다. 원인과 바꿀 값을 알려주는 오류를 냅니다.
- 표준 라이브러리 밖의 의존성을 추가하지 않고, 절대 경로를 코드에 넣지 않습니다.
- `IS_CHANGED`는 작성하지 않습니다. 노드 레지스트리가 모든 노드에 입력(파라미터, 입력 파일의 경로, 크기, 수정 시각) 기반 값을 붙입니다.

### 성공 기준

구현된 노드는 ComfyUI API(`/prompt`)로 이 노드 하나로 된 워크플로우를 실행해 테스트하며, 실행 테스트는 공식 github의 테스트 폴더나 원 논문에서 제공된 데이터셋을 이용합니다. 둘 다 없으면 nf-core/test-datasets에서 같은 종류의 자료를 찾습니다.

- **기준 결과**: 데이터셋에 기대 출력이 있으면 그 출력을, 없으면 같은 데이터와 같은 인자로 도구를 명령행에서 직접 실행한 결과를 사용합니다.
- **허용 범위**: 같은 데이터와 같은 인자(스레드 수 포함)로 도구를 명령행에서 3회 반복 실행하고, 반복 실행 간 항목별 최대 차이를 허용 범위로 정합니다. 결정적인 도구는 허용 범위가 0이므로 기준 결과와 같아야 합니다.
- **판정**: 노드 출력과 기준 결과의 항목별 차이가 모두 허용 범위 안에 있으면 구현 성공으로 인정합니다. 실행 시각, 경로처럼 실행마다 바뀌는 메타데이터 줄은 비교에서 제외하고, 제외한 줄을 기록합니다.
- 허용 범위를 벗어나면 노드가 인자를 도구에 그대로 전달했는지 `commands.jsonl`과 명령행 실행 명령을 대조해 원인을 찾아 고치고 다시 검증합니다.
- **형식 오류 확인**: 다른 형식의 파일(예: FASTQ 포트에 BAM)을 넣으면 도구를 실행하기 전에 위의 형식 오류가 나는지 테스트에 포함합니다.
- **연결 확인**: 이 노드의 입력을 만드는 저장소의 노드 하나와 이 노드의 출력을 받는 노드 하나를 골라, 세 노드를 이은 워크플로우를 ComfyUI API로 실행합니다. 값을 손으로 고치지 않고 끝까지 실행되어야 하며, 샘플 수, 순서, 샘플 id가 세 노드에서 같아야 합니다. 저장소에 이 노드를 쓰는 워크플로우(`workflows/*.api.json`)가 있으면 그 워크플로우도 수정 없이 실행되어야 합니다. ComfyUI는 입력 검증에 실패한 노드와 그 뒤 노드를 건너뛰고도 실행 상태를 `success`로 낼 수 있으므로, 상태만 보지 말고 `/prompt` 응답의 `node_errors`가 비어 있는지와 워크플로우의 모든 노드가 출력 파일을 만들었는지 확인합니다.

---

만들 도구: {도구 이름}
