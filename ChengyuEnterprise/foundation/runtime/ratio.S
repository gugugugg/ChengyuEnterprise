/*
 * 按币种精度入账。使用 128 位中间积，结算表只保留结果。
 * Win64  调用方保证分母为正，结果可落在有符号双字长内。
 */
        .text
        .p2align 4
        .globl cy_mul_ratio
        .def cy_mul_ratio; .scl 2; .type 32; .endef
cy_mul_ratio:
        movq    %rcx, %rax
        movq    %r8, %r9
        shrq    $1, %r9
        imulq   %rdx
        testq   %rdx, %rdx
        js      .Lcredit
        addq    %r9, %rax
        adcq    $0, %rdx
        jmp     .Lreduce

.Lcredit:
        subq    %r9, %rax
        sbbq    $0, %rdx
.Lreduce:
        idivq   %r8
        ret

        .p2align 4
        .globl cy_trunc_ratio
        .def cy_trunc_ratio; .scl 2; .type 32; .endef
cy_trunc_ratio:
        movq    %rcx, %rax
        imulq   %rdx
        idivq   %r8
        ret
