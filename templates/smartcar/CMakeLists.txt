cmake_minimum_required(VERSION 3.16)
project(smartcar LANGUAGES CXX)

option(SMARTCAR_CAMERA "Enable optional OpenCV camera input" OFF)
add_executable(smartcar main.cpp)
target_compile_features(smartcar PRIVATE cxx_std_17)
target_compile_options(smartcar PRIVATE -Wall -Wextra)

if(SMARTCAR_CAMERA)
    find_package(EdgeBoard CONFIG REQUIRED COMPONENTS OpenCV)
    target_compile_definitions(smartcar PRIVATE SMARTCAR_CAMERA=1)
    target_link_libraries(smartcar PRIVATE EdgeBoard::OpenCV)
endif()
