#include <assert.h>
#include <stdio.h>
#include <stdlib.h>

extern int changed(int current, int previous, int threshold);

int check(int current, int previous, int threshold) {
    assert(threshold >= 0);
    if (threshold < 0) return -1;
    int decision = changed(current, previous, threshold);
    return decision + 1;  // 1 = skip, 2 = store
}

int main(int argc, char **argv) {
    if (argc != 2) return 1;
    int result = check(90, 10, atoi(argv[1]));
    printf("status=%d\n", result);
    return 0;
}
