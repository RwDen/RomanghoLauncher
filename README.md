# Romangho

로망호 전용 Minecraft 런처, 모드팩 및 관리자 툴박스의 공식 배포 저장소입니다.

## 다운로드

- [로망호 웹사이트 — 런처 다운로드 및 설치 안내](https://rw-den.vercel.app/romangho-launcher/)
- [GitHub Releases — 전체 배포 파일 및 변경 이력](https://github.com/RwDen/RomanghoLauncher/releases)
- [최신 배포 정보 — 버전, 다운로드 주소, SHA-256 및 지원 환경](website/latest.json)

Windows x64 환경을 지원합니다. Minecraft Java Edition 이용 권한이 있는 Microsoft 계정과 인터넷 연결이 필요합니다. Minecraft, Fabric Loader 및 Java의 적용 버전은 최신 배포 정보를 참고하세요.

## 설치 및 실행

1. 웹사이트에서 Windows용 웹 설치 프로그램(`RomanghoSetup-*.exe`)을 다운로드합니다.
2. 설치 프로그램을 실행하여 안내에 따라 런처를 설치합니다.
3. 설치된 로망호 런처를 실행하고 Microsoft 계정으로 로그인합니다.
4. 런처의 안내에 따라 모드팩 설치 및 업데이트를 완료한 뒤 게임을 실행합니다.

런처는 Windows 사용자별 설치 방식을 사용하며, 실행에 필요한 .NET Desktop 런타임을 포함합니다.

ZIP 형태의 포터블 런처도 제공합니다. 포터블 버전을 사용할 경우 압축을 모두 해제하고 `RomanghoValley.Launcher.exe`를 실행하세요. 동봉된 `app` 폴더와 기존 사용자 데이터는 보존해야 합니다. 수동 모드팩 설치용 `.mrpack` 파일은 최신 배포 정보에서 확인할 수 있습니다.

## 셰이더 설정

신규 설치 후 런처 첫 실행 시 사용할 셰이더를 선택할 수 있습니다.

- 셰이더 미사용 (None)
- Mellow
- Complementary Reimagined
- Photon (권장)

Photon을 권장하지만 특정 셰이더가 기본값으로 강제 적용되지는 않습니다. PC 성능과 취향에 맞게 선택하세요. 기존 사용자의 셰이더 및 개인 설정은 업데이트 시 보존됩니다.

## 업데이트 및 사용자 데이터

런처와 모드팩의 버전은 각각 관리됩니다. 설치형 런처는 제공되는 런처 업데이트를 이용하며, 모드팩은 런처를 통해 배포된 최신 버전으로 업데이트할 수 있습니다. 모드팩 배포에는 서명된 [stable 매니페스트](client-packs/stable.json)를 사용합니다. 런처는 매니페스트의 서명을 검증합니다.

설치형 런처의 기본 저장 경로는 다음과 같습니다.

| 구분 | 경로 |
| --- | --- |
| 프로그램 | `%LOCALAPPDATA%\Programs\Romangho` |
| 사용자 데이터 | `%LOCALAPPDATA%\Romangho\data` |

- 프로그램 파일과 사용자 데이터는 분리하여 관리합니다.
- 신규 설치용 음량 설정은 신규 사용자에게만 적용하며, 기존 사용자의 음량, 셰이더 및 개인 설정은 보존합니다.
- 설치형 런처를 제거하더라도 사용자 데이터 폴더는 보존됩니다.
- 포터블 런처를 수동 교체할 때는 기존 `data` 폴더를 삭제하거나 덮어쓰지 마세요. 설치 방식을 변경하기 전에는 기존 데이터를 별도로 백업하는 것을 권장합니다.

## 배포 정보

[`website/latest.json`](website/latest.json)은 현재 공개된 런처 및 모드팩의 버전, 다운로드 경로, 파일 크기, SHA-256, 배포 revision 및 지원 환경을 확인하기 위한 배포 메타데이터입니다. 제품 버전과 배포 revision은 서로 다른 값입니다.

파일 공개, 운영 서버 패치 적용 및 서버 개방은 별개의 단계입니다. 배포 파일의 공개만으로 운영 서버의 적용 또는 개방 여부를 판단하지 마세요.

## 관리자 툴박스 및 운영 안전

관리자 툴박스는 운영자를 위한 별도 도구입니다. 서버 관리 기능에는 관리 에이전트, root 소유 정책, SSH 키 및 호스트 지문 설정이 필요하며 기본값은 접근 거부입니다. 공지 관리 기능은 사용자별 GitHub 인증을 사용합니다.

서버 패치에는 정상 종료, 동일 시점 전체 백업 및 복원 검증이 선행되어야 합니다. 저장이 불확실하면 emergency 상태를 유지하고 자동 재시작하지 않습니다. Linux 서비스, guard 및 관리 에이전트의 실제 연동은 서버 개방 전에 확인해야 합니다.

## Website source

웹사이트의 정적 소스는 [`website/site`](website/site)에 있으며, 기존 `rw-den` Vercel 프로젝트에 배포합니다. 웹사이트 에셋의 원본 주소와 해시는 [`assets-sources.json`](website/site/assets-sources.json)에서 관리합니다.

버전, 배포 파일 주소, 파일 크기, 해시 및 revision은 배포 메타데이터와 각 릴리스에서 관리하며, README는 설치 방식이나 사용자 데이터 정책 등 지속적인 안내 사항이 변경될 때 갱신합니다.

---

Independent community software, not an official Minecraft or Microsoft product. Third-party mods and shaders retain their respective licenses.
