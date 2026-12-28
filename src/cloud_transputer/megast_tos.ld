/* SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 */
ENTRY(_start)
SECTIONS {
    . = 0;
    .text : { *(.text.start) *(.text*) *(.rodata*) . = ALIGN(4); }
    .data : { *(.data*) *(.got*) }
    .bss (NOLOAD) : { *(.bss*) *(COMMON) }
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
ASSERT(_start == 0, "invalid entry")
ASSERT(SIZEOF(.data) == 0, "unexpected initialized data")
ASSERT(SIZEOF(.bss) == 8192, "unexpected stack / BSS size")
ASSERT(SIZEOF(.text) + SIZEOF(.bss) < 32768, "PC-relative range exceeded")
