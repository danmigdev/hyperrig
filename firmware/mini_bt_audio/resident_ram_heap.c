#include "resident_ram_heap.h"

/* Supplied only by the independently frozen-ELF verified RAM-heap import map. */
extern void *hr_bt_resident_import_ram_malloc_5740(void);
extern void hr_bt_resident_import_ram_free(void *memory);

void *hr_bt_resident_ram_malloc_5740(void)
{
    return hr_bt_resident_import_ram_malloc_5740();
}

void hr_bt_resident_ram_free(void *memory)
{
    hr_bt_resident_import_ram_free(memory);
}
