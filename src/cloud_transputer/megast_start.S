/* SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 * Copyright 2026 Ingolf Lohmann.
 * Atari TOS AUTO program for the MC68000. All addresses are PC relative.
 * No NatFeats, host file system, libc or Linux system calls.
 */
        .section .text.start,"ax",@progbits
        .globl _start
_start:
        lea     stack_top(%pc),%sp
        bsr.w   qikvrt_seed
        move.l  %d0,%d4
        bsr.w   qikvrt_seed_bits
        addi.b  #48,%d0
        lea     width(%pc),%a0
        move.b  %d0,(%a0)

        lea     decimal(%pc),%a0
        move.l  %d4,%d0
        divu.w  #10,%d0
        addi.b  #48,%d0
        move.b  %d0,(%a0)+
        swap    %d0
        addi.b  #48,%d0
        move.b  %d0,(%a0)

        lea     binary(%pc),%a0
        moveq   #5,%d1
digit:
        moveq   #48,%d0
        btst    %d1,%d4
        beq.s   zero
        addq.b  #1,%d0
zero:
        move.b  %d0,(%a0)+
        dbra    %d1,digit

        pea     message(%pc)
        move.w  #9,-(%sp)          /* GEMDOS Cconws */
        trap    #1
        addq.l  #6,%sp
        move.w  #839,%d5           /* 840 frames, 12 s on monochrome */
frame:
        move.w  #37,-(%sp)         /* XBIOS Vsync */
        trap    #14
        addq.l  #2,%sp
        dbra    %d5,frame
        clr.w   -(%sp)             /* Pterm0 */
        trap    #1

message:
        .ascii  "\033E\r\n"
        .ascii  "    QIK-VRT      /      MC68000      /      Atari TOS\r\n"
        .ascii  "    ---------------------------------------------------\r\n\r\n"
        .ascii  "    QIKVRT_SEED="
decimal:.ascii  "00"
        .ascii  " BITS="
width:  .ascii  "0"
        .ascii  " BINARY="
binary: .ascii  "000000"
        .asciz  "\r\n\r\n    Weiter zum Desktop nach 840 Bildwechseln.\r\n"
        .section .bss
        .balign 4
        .space 8192
stack_top:
