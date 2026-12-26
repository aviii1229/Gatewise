# Bundled software and assets

The application uses local models with no external face registry. Check dataset provenance, intended use and applicable licensing for the deployment jurisdiction. Adjacent upstream license files accompany the weights. Verify byte integrity with `sha256sum -c models/SHA256SUMS`.

| Asset | Upstream |
|---|---|
| YOLOX Tiny ONNX | [Megvii YOLOX release 0.1.1rc0](https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.onnx), [Apache 2.0](../models/yolox.LICENSE) |
| YuNet March 2023 | [OpenCV Zoo](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet), [MIT](../models/face_detection_yunet.LICENSE) |
| SFace December 2021 | [OpenCV Zoo](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface), [Apache 2.0](../models/face_recognition_sface.LICENSE) |
| Lucide icons | [Lucide](https://lucide.dev), [license](../static/lucide.LICENSE) |
| Inter Latin variable font | [Fontsource](https://fontsource.org/fonts/inter), [license](../static/inter.LICENSE) |

Python packages and transitive versions appear in requirements.lock. ReportLab supplies the Vera fonts used by PDF exports. The synthetic camera stills and portrait sheet were generated for this demo. The procedural replay is produced by simulation.py. No user-supplied biometric data or credentials are bundled.
