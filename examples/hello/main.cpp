#include <iostream>
#ifndef __aarch64__
#error "Expected an AArch64 cross compiler"
#endif
int main() {
    std::cout << "Hello, EdgeBoard!" << std::endl;
}
