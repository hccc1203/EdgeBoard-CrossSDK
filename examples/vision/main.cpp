#include <iostream>
#include <opencv2/opencv.hpp>

int main() {
    cv::Mat pixel(1, 1, CV_8UC3, cv::Scalar(255, 255, 255)), gray;
    cv::cvtColor(pixel, gray, cv::COLOR_BGR2GRAY);
    std::cout << "OpenCV " << CV_VERSION << " gray=" << cv::sum(gray)[0] << '\n';
    return cv::sum(gray)[0] == 255 ? 0 : 1;
}
