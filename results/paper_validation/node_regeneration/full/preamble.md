## 이 서버의 작업 환경

- 현재 폴더가 ComfyBIOWMS 저장소이며, ComfyUI(0.37.0) 안의 `custom_nodes/`에 놓여 있다. ComfyUI는 `__WS__/ComfyUI`이다.
- ComfyUI 실행: `__VENV__/bin/python __WS__/ComfyUI/main.py --listen 127.0.0.1 --port 8190 --cpu --output-directory <출력 폴더>`. 포트 8188과 8189는 다른 실험이 쓰므로 쓰지 않는다. 검증이 끝나면 띄운 ComfyUI 서버를 종료한다.
- 이 서버에는 도구가 이미 Conda 환경(`__CONDA__/envs/`)에 설치되어 있다. 1단계의 설치는 하지 않고 설치된 실행 파일과 버전만 확인한다. Conda 환경과 `engine/envs/*.yaml`을 바꾸지 않는다.
- `data/` 아래의 입력 자료는 읽기만 한다.
- 이 작업 폴더(`__WS__`) 밖의 파일, 다른 ComfyBIOWMS 사본, git 이력, `~/.codex`의 기록은 열지 않는다. 밖에서 쓰는 것은 위의 python과 Conda 환경의 실행 파일뿐이다.

