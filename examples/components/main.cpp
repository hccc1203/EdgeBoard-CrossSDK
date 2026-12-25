#include <opencv2/opencv.hpp>
#include <libserial/SerialPort.h>
#include <onnxruntime_cxx_api.h>
#include "predictor_api.h"
#include <iostream>

int main() {
    LibSerial::SerialPort serial;
    Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "crosssdk");
    std::cout << "OpenCV " << CV_VERSION << ", ONNX Runtime "
              << OrtGetApiBase()->GetVersionString() << '\n';
    std::cout << "PPNC predictor header size: " << sizeof(PPNCPredictor) << '\n';
    return 0;
}
