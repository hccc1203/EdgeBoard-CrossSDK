#include "lane.h"

#include <array>
#include <cstdio>
#include <cstring>

#ifdef SMARTCAR_CAMERA
#include <opencv2/opencv.hpp>
#endif

static int self_test() {
    std::array<uint8_t, 320> row{};
    for (int expected : {-40, 0, 40}) {
        row.fill(20);
        const int center = 160 + expected;
        for (int x = center - 10; x <= center + 10; ++x) row[x] = 230;
        row[4] = 255;  // A reflection should not move the measured center.
        int offset = 0;
        if (!lane_offset(row.data(), row.size(), &offset) || offset != expected) return 1;
        std::printf("offset_px=%d\n", offset);
    }
    int offset = 40;
    row.fill(0);
    if (lane_offset(row.data(), row.size(), &offset) || offset != 0) return 1;
    row.fill(255);
    if (lane_offset(row.data(), row.size(), &offset)) return 1;
    std::puts("PASS: left, center, right, lost, overexposed");
    return 0;
}

#ifdef SMARTCAR_CAMERA
static int read_camera(const char *device) {
    cv::VideoCapture capture(device, cv::CAP_V4L2);
    if (!capture.isOpened()) {
        std::fprintf(stderr, "Cannot open %s\n", device);
        return 1;
    }
    cv::Mat frame, gray;
    for (int i = 0; i < 100; ++i) {
        if (!capture.read(frame) || frame.empty()) {
            std::fprintf(stderr, "Frame %d unavailable\n", i);
            return 1;
        }
        cv::cvtColor(frame, gray, cv::COLOR_BGR2GRAY);
        int offset = 0;
        if (lane_offset(gray.ptr<uint8_t>(gray.rows * 3 / 4), gray.cols, &offset))
            std::printf("frame=%d offset_px=%d\n", i, offset);
        else
            std::printf("frame=%d lost\n", i);
    }
    return 0;
}
#endif

int main(int argc, char **argv) {
    if (argc == 1) return self_test();
#ifdef SMARTCAR_CAMERA
    if (argc == 3 && std::strcmp(argv[1], "--camera") == 0) return read_camera(argv[2]);
    std::fputs("Usage: smartcar [--camera /dev/video0]\n", stderr);
#else
    (void)argv;
    std::fputs("For camera input rebuild with -D SMARTCAR_CAMERA=ON\n", stderr);
#endif
    return 2;
}
