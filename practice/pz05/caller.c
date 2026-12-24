#include <assert.h>
#include <stdint.h>

extern int exceeds_deadband(uint64_t delta, uint64_t threshold);

int check_deadband(uint64_t delta, uint64_t threshold)
{
    int decision = exceeds_deadband(delta, threshold);
    assert(decision == 0 || decision == 1);
    return decision;
}
