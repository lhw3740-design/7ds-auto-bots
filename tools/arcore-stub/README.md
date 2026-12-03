# 가짜 AR 부품 (com.google.ar.core 스텁)

블루스택 에어에는 진짜 "Google Play Services for AR"이 설치되지 않는다(INSTALL_FAILED_INVALID_APK).
그런데 게임이 전투 입장 때 AR 부품이 있는지 확인하고 없으면 설치 안내를 띄운다.
→ 같은 패키지 이름(com.google.ar.core)·버전만 가진 **코드 없는 빈 앱**을 설치해 "있음"으로 보이게 하려는 시도.

빌드 (apktool 2.10.0 + uber-apk-signer 1.3.0, 디버그 키 서명):
```
java -jar apktool.jar b tools/arcore-stub -o arstub-unsigned.apk
java -jar uber-apk-signer.jar -a arstub-unsigned.apk -o out
```
설치/제거 (맥):
```
HDADB=/Applications/BlueStacks.app/Contents/MacOS/hd-adb
$HDADB -s 127.0.0.1:5555 install out/arstub-aligned-debugSigned.apk
$HDADB -s 127.0.0.1:5555 uninstall com.google.ar.core
```
주의: AR 사진 기능은 당연히 동작하지 않는다(누르면 오류/튕김 가능). 진짜 AR 부품을 설치하려면 먼저 이 스텁을 지워야 한다.
