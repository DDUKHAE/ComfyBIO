## 사용자 피드백: 노드 위젯 순서

ComfyUI 화면에서 워크플로우(`workflows/paper_gse110004_methods.json`)를 불러와 보니, 대부분의 노드에서 `extra_command`
입력란이 노드 중간에 있다. 그 아래에 `max_parallel`, `output_dir`, 또는 다른 파라미터 위젯이 온다. `extra_command`는 위젯으로
두지 않은 나머지 옵션을 적는 칸이므로, 노드에서 가장 아래에 와야 한다.

요청: `nodes/`의 모든 노드에서 `extra_command`가 마지막 입력이 되도록 `INPUT_TYPES`의 순서를 고친다(`required` 다음에
`optional` 순서로 화면에 표시된다). 다른 입력의 순서, 이름, 형식, 기본값과 `run`의 동작은 바꾸지 않는다. 확인은 다음처럼 한다.

- 모든 노드 클래스에 대해 `INPUT_TYPES()`의 `required`와 `optional`을 이어 붙인 순서에서 `extra_command`가 마지막인지 검사하는
  테스트를 추가하고, 기존 테스트가 모두 통과하는지 확인한다.
- 워크플로우 JSON 파일은 고치지 않는다.
