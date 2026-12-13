#ifndef CY_BASE_H
#define CY_BASE_H

#include <stdint.h>
#include <stddef.h>

#if defined(_WIN32)
# if defined(CY_EXPORTS)
#  define CY_API __declspec(dllexport)
# else
#  define CY_API __declspec(dllimport)
# endif
#else
# define CY_API
#endif

#ifdef __cplusplus
# define CY_BEGIN extern "C" {
# define CY_END }
#else
# define CY_BEGIN
# define CY_END
#endif

typedef int64_t cy_amount;
typedef int64_t cy_quantity;
typedef int32_t cy_status;

enum cy_result {
    CY_OK = 0,
    CY_BAD_ENTRY = 1,
    CY_NOT_FOUND = 2,
    CY_UNSUPPORTED = 3,
    CY_INCOMPLETE = 4,
    CY_NO_STOCK = 5,
    CY_CLOSED = 6,
    CY_INCONSISTENT = 7,
    CY_CAPACITY = 8,
    CY_DUPLICATED = 9,
    CY_NOT_ELIGIBLE = 10,
    CY_DEFERRED = 11
};

enum cy_precision {
    CY_WHOLE = 1000,
    CY_BASIS = 10000
};

CY_BEGIN

/* 本机计算的输入、结果均为最小货币单位。比率按万分之一记录。 */
int64_t cy_mul_ratio(int64_t value, int64_t multiplier, int64_t denominator);
int64_t cy_trunc_ratio(int64_t value, int64_t multiplier, int64_t denominator);
CY_API const char *cy_message(cy_status result);

CY_END
#endif
