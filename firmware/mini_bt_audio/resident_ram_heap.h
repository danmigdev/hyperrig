/* Private bindings to the verified distinct resident RAM heap, not dlmalloc. */
#ifndef HYPERRIG_BT_AUDIO_RESIDENT_RAM_HEAP_H
#define HYPERRIG_BT_AUDIO_RESIDENT_RAM_HEAP_H

/* No arguments: the genuine resident body is specialized to 5740 bytes.
 * Returns its actual r0 pointer. In the pinned base the zero-sized RAM arena
 * makes it return NULL before lazy initialization. This is a real provider call,
 * not a manufactured failure or an ordinary-heap allocation. No arena is added. */
void *hr_bt_resident_ram_malloc_5740(void);

/* r0=RAM-heap pointer. The pinned zero..zero bounds accept NULL only; any nonzero
 * pointer reaches the genuine resident fatal path. Never pass an ordinary-heap
 * or effect-pool pointer. A different usable arena requires new independent
 * proof, not a change of linker addresses or an alias to ordinary free. */
void hr_bt_resident_ram_free(void *memory);

#endif
