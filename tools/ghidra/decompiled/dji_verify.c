// ==== __libc_init @ 00010924 (size~12) ====

void __libc_init(void)

{
  (*(code *)PTR___libc_init_0001af88)();
  return;
}


// ==== __cxa_atexit @ 00010930 (size~12) ====

void __cxa_atexit(void)

{
  (*(code *)PTR___cxa_atexit_0001af8c)();
  return;
}


// ==== getopt_long @ 0001093c (size~12) ====

void getopt_long(void)

{
  (*(code *)PTR_getopt_long_0001af90)();
  return;
}


// ==== printf @ 00010948 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int printf(char *__format,...)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_printf_0001af94)(__format);
  return iVar1;
}


// ==== fprintf @ 00010954 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int fprintf(FILE *__stream,char *__format,...)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_fprintf_0001af98)(__stream);
  return iVar1;
}


// ==== exit @ 00010960 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void exit(int __status)

{
  (*(code *)PTR_exit_0001af9c)(__status);
  return;
}


// ==== fputs @ 0001096c (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int fputs(char *__s,FILE *__stream)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_fputs_0001afa0)(__s);
  return iVar1;
}


// ==== strcmp @ 00010978 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int strcmp(char *__s1,char *__s2)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_strcmp_0001afa4)(__s1);
  return iVar1;
}


// ==== __stack_chk_fail @ 00010984 (size~12) ====

void __stack_chk_fail(void)

{
  (*(code *)PTR___stack_chk_fail_0001afa8)();
  return;
}


// ==== memset @ 00010990 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void * memset(void *__s,int __c,size_t __n)

{
  void *pvVar1;
  
  pvVar1 = (void *)(*(code *)PTR_memset_0001afac)(__s);
  return pvVar1;
}


// ==== strncpy @ 0001099c (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

char * strncpy(char *__dest,char *__src,size_t __n)

{
  char *pcVar1;
  
  pcVar1 = (char *)(*(code *)PTR_strncpy_0001afb0)(__dest);
  return pcVar1;
}


// ==== memcpy @ 000109a8 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void * memcpy(void *__dest,void *__src,size_t __n)

{
  void *pvVar1;
  
  pvVar1 = (void *)(*(code *)PTR_memcpy_0001afb4)(__dest);
  return pvVar1;
}


// ==== memcmp @ 000109b4 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int memcmp(void *__s1,void *__s2,size_t __n)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_memcmp_0001afb8)(__s1);
  return iVar1;
}


// ==== fopen @ 000109c0 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

FILE * fopen(char *__filename,char *__modes)

{
  FILE *pFVar1;
  
  pFVar1 = (FILE *)(*(code *)PTR_fopen_0001afbc)(__filename);
  return pFVar1;
}


// ==== malloc @ 000109cc (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void * malloc(size_t __size)

{
  void *pvVar1;
  
  pvVar1 = (void *)(*(code *)PTR_malloc_0001afc0)(__size);
  return pvVar1;
}


// ==== fread @ 000109d8 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

size_t fread(void *__ptr,size_t __size,size_t __n,FILE *__stream)

{
  size_t sVar1;
  
  sVar1 = (*(code *)PTR_fread_0001afc4)(__ptr);
  return sVar1;
}


// ==== fwrite @ 000109e4 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

size_t fwrite(void *__ptr,size_t __size,size_t __n,FILE *__s)

{
  size_t sVar1;
  
  sVar1 = (*(code *)PTR_fwrite_0001afc8)(__ptr);
  return sVar1;
}


// ==== fclose @ 000109f0 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int fclose(FILE *__stream)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_fclose_0001afcc)(__stream);
  return iVar1;
}


// ==== free @ 000109fc (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void free(void *__ptr)

{
  (*(code *)PTR_free_0001afd0)(__ptr);
  return;
}


// ==== system @ 00010a08 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int system(char *__command)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_system_0001afd4)(__command);
  return iVar1;
}


// ==== __aeabi_llsr @ 00010a14 (size~12) ====

void __aeabi_llsr(void)

{
  (*(code *)PTR___aeabi_llsr_0001afd8)();
  return;
}


// ==== open @ 00010a20 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int open(char *__file,int __oflag,...)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_open_0001afdc)(__file);
  return iVar1;
}


// ==== mmap @ 00010a2c (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void * mmap(void *__addr,size_t __len,int __prot,int __flags,int __fd,__off_t __offset)

{
  void *pvVar1;
  
  pvVar1 = (void *)(*(code *)PTR_mmap_0001afe0)(__addr);
  return pvVar1;
}


// ==== __memcpy_chk @ 00010a38 (size~12) ====

void __memcpy_chk(void)

{
  (*(code *)PTR___memcpy_chk_0001afe4)();
  return;
}


// ==== munmap @ 00010a44 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int munmap(void *__addr,size_t __len)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_munmap_0001afe8)(__addr);
  return iVar1;
}


// ==== close @ 00010a50 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int close(int __fd)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_close_0001afec)(__fd);
  return iVar1;
}


// ==== strstr @ 00010a5c (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

char * strstr(char *__haystack,char *__needle)

{
  char *pcVar1;
  
  pcVar1 = (char *)(*(code *)PTR_strstr_0001aff0)(__haystack);
  return pcVar1;
}


// ==== strtok @ 00010a68 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

char * strtok(char *__s,char *__delim)

{
  char *pcVar1;
  
  pcVar1 = (char *)(*(code *)PTR_strtok_0001aff4)(__s);
  return pcVar1;
}


// ==== strlen @ 00010a74 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

size_t strlen(char *__s)

{
  size_t sVar1;
  
  sVar1 = (*(code *)PTR_strlen_0001aff8)(__s);
  return sVar1;
}


// ==== puts @ 00010a80 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int puts(char *__s)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_puts_0001affc)(__s);
  return iVar1;
}


// ==== entry @ 00010a90 (size~100) ====

/* WARNING: Control flow encountered bad instruction data */

void processEntry entry(undefined4 param_1,undefined1 param_2)

{
  int iVar1;
  undefined1 uStack00000000;
  undefined4 local_18;
  undefined4 local_14;
  undefined4 local_10;
  
  iVar1 = DAT_00010af4 + 0x10aa8;
  local_18 = *(undefined4 *)(iVar1 + DAT_00010af8);
  local_14 = *(undefined4 *)(iVar1 + DAT_00010afc);
  local_10 = *(undefined4 *)(iVar1 + DAT_00010b00);
  __libc_init(&param_2,0,*(undefined4 *)(iVar1 + DAT_00010b04),&local_18);
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== FUN_00010b08 @ 00010b08 (size~56) ====

undefined4 FUN_00010b08(undefined4 param_1)

{
  undefined4 uVar1;
  
  uVar1 = __cxa_atexit(param_1,0,DAT_00010b40 + 0x10b2c);
  return uVar1;
}


// ==== FUN_00010b44 @ 00010b44 (size~314) ====

int FUN_00010b44(int param_1,undefined4 *param_2)

{
  int iVar1;
  char *pcVar2;
  undefined4 *puVar3;
  undefined4 uVar4;
  int iVar5;
  int *piVar6;
  int *piVar7;
  undefined4 *puVar8;
  int iVar9;
  int iVar10;
  undefined4 *puVar11;
  
  iVar9 = DAT_00010c80 + 0x10b5e;
  iVar10 = DAT_00010c84 + 0x10b60;
  puVar8 = (undefined4 *)(DAT_00010c88 + 0x10b62);
  iVar5 = DAT_00010c8c + 0x10b64;
  puVar11 = param_2;
  do {
    iVar1 = getopt_long(param_1,param_2,iVar9,iVar10,0,puVar11);
    if (iVar1 < 0) {
      if (**(int **)(iVar5 + DAT_00010cb0) == param_1) {
        fputs((char *)(DAT_00010cb4 + 0x10bf8),(FILE *)(*(int *)(iVar5 + DAT_00010ca4) + 0xa8));
        pcVar2 = (char *)(DAT_00010cb8 + 0x10c02);
      }
      else {
        piVar6 = (int *)(DAT_00010cbc + 0x10c0c);
        *piVar6 = param_2[**(int **)(iVar5 + DAT_00010cb0)];
        piVar7 = (int *)(DAT_00010cc0 + 0x10c12);
        if (*piVar7 != 0) {
          FUN_00010ce4(*(undefined4 *)(DAT_00010ccc + 0x10c2e));
          iVar5 = FUN_000113a4();
          if (iVar5 == 0) {
            iVar5 = FUN_000111e4(*piVar6,*(undefined4 *)(DAT_00010cd8 + 0x10c4e),*piVar7,0x400000,
                                 *(undefined4 *)(DAT_00010cd4 + 0x10c4a));
            if (iVar5 != 0) {
              printf((char *)(DAT_00010cdc + 0x10c6a),(char *)*piVar6,iVar5);
              return iVar5;
            }
            iVar5 = *piVar6;
            pcVar2 = (char *)(DAT_00010ce0 + 0x10c76);
            iVar9 = 0;
          }
          else {
            pcVar2 = (char *)(DAT_00010cd0 + 0x10c42);
            iVar9 = iVar5;
          }
          printf(pcVar2,iVar5);
          return iVar9;
        }
        fputs((char *)(DAT_00010cc4 + 0x10c1e),(FILE *)(*(int *)(iVar5 + DAT_00010ca4) + 0xa8));
        pcVar2 = (char *)(DAT_00010cc8 + 0x10c28);
      }
LAB_00010bd6:
      printf(pcVar2,(char *)*param_2);
      iVar5 = -1;
LAB_00010be0:
                    /* WARNING: Subroutine does not return */
      exit(iVar5);
    }
    if (iVar1 == 0x68) {
      printf((char *)(DAT_00010c94 + 0x10b9c),(char *)*param_2);
      iVar5 = 0;
      goto LAB_00010be0;
    }
    puVar3 = *(undefined4 **)(iVar5 + DAT_00010c90);
    if (iVar1 < 0x69) {
      if (iVar1 == 0x48) {
        uVar4 = *puVar3;
        puVar3 = (undefined4 *)(DAT_00010c9c + 0x10bba);
      }
      else {
        if (iVar1 != 99) {
LAB_00010bc4:
          fprintf((FILE *)(*(int *)(iVar5 + DAT_00010ca4) + 0xa8),(char *)(DAT_00010ca8 + 0x10bce),
                  (uchar)iVar1);
          pcVar2 = (char *)(DAT_00010cac + 0x10bd8);
          goto LAB_00010bd6;
        }
        uVar4 = *puVar3;
        puVar3 = (undefined4 *)(DAT_00010c98 + 0x10bb2);
      }
LAB_00010bc0:
      *puVar3 = uVar4;
    }
    else {
      if (iVar1 != 0x6e) {
        if (iVar1 != 0x6f) goto LAB_00010bc4;
        uVar4 = *puVar3;
        puVar3 = (undefined4 *)(DAT_00010ca0 + 0x10bc2);
        goto LAB_00010bc0;
      }
      *puVar8 = *puVar3;
    }
  } while( true );
}


// ==== FUN_00010ce4 @ 00010ce4 (size~32) ====

undefined4 FUN_00010ce4(int param_1)

{
  int iVar1;
  undefined4 local_4;
  
  iVar1 = 0;
  local_4 = 0;
  if (param_1 != 0) {
    local_4 = 0;
    do {
      if (*(char *)(param_1 + iVar1) == '\0') break;
      *(char *)((int)&local_4 + iVar1) = *(char *)(param_1 + iVar1);
      iVar1 = iVar1 + 1;
    } while (iVar1 != 4);
  }
  return local_4;
}


// ==== FUN_00010d04 @ 00010d04 (size~194) ====

void FUN_00010d04(int param_1,char *param_2,char *param_3)

{
  int *piVar1;
  char *__format;
  int iVar2;
  int iVar3;
  undefined4 uVar4;
  undefined4 local_40;
  undefined1 auStack_3c [32];
  int local_1c;
  
  piVar1 = *(int **)(DAT_00010dc8 + 0x10d14 + DAT_00010dcc);
  local_1c = *piVar1;
  iVar3 = *(int *)(param_1 + 0x10);
  local_40 = 0;
  if ((param_2 < (char *)0x1e0) || (param_2 < (char *)(iVar3 + *(int *)(param_1 + 0x14)))) {
    __format = (char *)(DAT_00010dd0 + 0x10d3e);
    iVar3 = DAT_00010dd4 + 0x10d40;
    uVar4 = 0x5f;
    param_3 = param_2;
LAB_00010da8:
    printf(__format,iVar3,uVar4,param_3);
  }
  else {
    if ((param_3 != (char *)0x0) && (iVar2 = strcmp((char *)(param_1 + 0x40),param_3), iVar2 == 0))
    {
      iVar2 = FUN_00011484(*(undefined4 *)(param_1 + 0x28),&local_40);
      if (iVar2 == 0) {
        __format = (char *)(DAT_00010de0 + 0x10d78);
        iVar3 = DAT_00010de4 + 0x10d7a;
        uVar4 = 0x6b;
        param_3 = *(char **)(param_1 + 0x28);
      }
      else {
        FUN_00011a80(param_1,*(undefined4 *)(param_1 + 0x10),auStack_3c);
        iVar3 = FUN_00011c28(iVar2,param_1 + iVar3,0x100,auStack_3c,0x20);
        if (iVar3 != 0) {
          iVar3 = *(int *)(param_1 + 0x14) + *(int *)(param_1 + 0x10);
          goto LAB_00010db4;
        }
        __format = (char *)(DAT_00010de8 + 0x10da4);
        iVar3 = DAT_00010dec + 0x10da6;
        uVar4 = 0x74;
      }
      goto LAB_00010da8;
    }
    printf((char *)(DAT_00010dd8 + 0x10d58),(char *)(DAT_00010ddc + 0x10d5a),100);
  }
  iVar3 = -1;
LAB_00010db4:
  if (local_1c != *piVar1) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(iVar3);
  }
  return;
}


// ==== FUN_00010df0 @ 00010df0 (size~180) ====

void FUN_00010df0(int param_1,undefined4 param_2)

{
  int iVar1;
  undefined4 uVar2;
  int *piVar3;
  int local_134;
  undefined1 auStack_130 [244];
  undefined1 auStack_3c [16];
  undefined1 auStack_2c [16];
  int local_1c;
  
  piVar3 = *(int **)(DAT_00010ea4 + 0x10dfc + DAT_00010ea8);
  local_1c = *piVar3;
  local_134 = 0;
  memset(auStack_3c,0,0x10);
  iVar1 = FUN_00011484(*(undefined4 *)(param_1 + 0x2c),&local_134);
  if (iVar1 == 0) {
    printf((char *)(DAT_00010eac + 0x10e28),(char *)(DAT_00010eb0 + 0x10e2a),0x36,
           *(uint *)(param_1 + 0x2c));
    uVar2 = 0xffffffff;
  }
  else {
    iVar1 = FUN_00012110(iVar1,local_134 << 3,auStack_130);
    if (iVar1 < 0) {
      printf((char *)(DAT_00010eb4 + 0x10e4c),(char *)(DAT_00010eb8 + 0x10e4e),0x3b);
      uVar2 = 0xfffffffe;
    }
    else {
      FUN_000129c4(param_1 + 0x30,auStack_2c,0x10,auStack_130,auStack_3c,0);
      iVar1 = FUN_00012110(auStack_2c,0x80,param_2);
      if (iVar1 < 0) {
        printf((char *)(DAT_00010ebc + 0x10e86),(char *)(DAT_00010ec0 + 0x10e88),0x43);
        uVar2 = 0xfffffffd;
      }
      else {
        uVar2 = 0;
      }
    }
  }
  if (local_1c != *piVar3) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(uVar2);
  }
  return;
}


// ==== FUN_00010ec4 @ 00010ec4 (size~64) ====

undefined4 FUN_00010ec4(char *param_1,char *param_2,undefined4 param_3)

{
  if (param_2 == (char *)0x0) {
    printf((char *)(DAT_00010f04 + 0x10eda),(char *)(DAT_00010f08 + 0x10ed8),0xd);
    return 0xffffffff;
  }
  memset(param_1,0,0x470);
  FUN_000117d4(param_1 + 0x2f8);
  strncpy(param_1,param_2,0x20);
  *(undefined4 *)(param_1 + 0x20) = param_3;
  return 0;
}


// ==== FUN_00010f0c @ 00010f0c (size~552) ====

uint FUN_00010f0c(int param_1,void *param_2,uint param_3,void *param_4,uint param_5)

{
  uint __n;
  char *__format;
  int iVar1;
  uint uVar2;
  undefined4 uVar3;
  uint uVar4;
  uint uVar5;
  void *__dest;
  uint uVar6;
  size_t sVar7;
  
  if ((param_3 & 0x1f) != 0) {
    printf((char *)(DAT_00011134 + 0x10f32),(char *)(DAT_00011138 + 0x10f2e),0xac,0x20);
    return 0xffffffff;
  }
  __n = 0;
  if (*(char *)(param_1 + 0x2e8) == '\0') {
    __n = FUN_00010d04(param_2,param_3,param_1);
    if ((int)__n < 0) {
      printf((char *)(DAT_0001113c + 0x10f5c),(char *)(DAT_00011140 + 0x10f5a),0xb3);
      return __n;
    }
    __dest = (void *)(param_1 + 0x24);
    memcpy(__dest,param_2,__n - 0x100);
    param_2 = (void *)((int)param_2 + __n);
    param_3 = param_3 - __n;
    *(undefined1 *)(param_1 + 0x2e8) = 1;
    if ((*(int *)(param_1 + 0x20) << 0x1f < 0) && (*(int *)(param_1 + 0x50) != 0)) {
      for (iVar1 = 0; iVar1 != *(int *)(param_1 + 0xc0); iVar1 = iVar1 + 1) {
        if (-1 < *(int *)((int)__dest + iVar1 * 0x20 + 0xcc) << 0x1f) {
          *(undefined1 *)(param_1 + 0x2e9) = 1;
          iVar1 = FUN_00010df0(__dest,param_1 + 0x368);
          if (iVar1 != 0) {
            return 0xffffffff;
          }
          break;
        }
      }
    }
    if (param_4 == (void *)0x0) {
      __n = 0;
    }
    else if ((*(uint *)(param_1 + 0x20) & 2) == 0) {
      __n = 0;
    }
    else {
      if (param_5 < __n) {
        __format = (char *)(DAT_00011144 + 0x10fc0);
        iVar1 = DAT_00011148 + 0x10fc2;
        uVar3 = 200;
        goto LAB_00010fc2;
      }
      memcpy(param_4,param_2,__n);
      param_5 = param_5 - __n;
      param_4 = (void *)((int)param_4 + __n);
    }
  }
  uVar4 = *(uint *)(param_1 + 0x2e4);
  uVar2 = *(uint *)(param_1 + 0x3c);
  if (uVar2 <= uVar4) {
    printf((char *)(DAT_0001114c + 0x10ff2),(char *)(DAT_00011150 + 0x10ff4),0xd2);
    return 0;
  }
  if (uVar2 < param_3 + uVar4) {
    param_3 = uVar2 - uVar4;
  }
  FUN_00011828(param_1 + 0x2f8,param_2,param_3);
  *(uint *)(param_1 + 0x2e4) = *(int *)(param_1 + 0x2e4) + param_3;
  if (param_4 == (void *)0x0) {
    return 0;
  }
  if (param_5 == 0) {
    return 0;
  }
  if (param_3 <= param_5) {
    do {
      if (param_3 == 0) {
        return __n;
      }
      iVar1 = param_1 + 0x24 + (*(int *)(param_1 + 0x2ec) + 6) * 0x20;
      uVar6 = *(int *)(iVar1 + 8) + 0x1fU & 0xffffffe0;
      uVar4 = uVar6 - *(int *)(param_1 + 0x2f0);
      uVar5 = *(uint *)(iVar1 + 0xc) & 1 ^ 1;
      uVar2 = uVar4;
      if (param_3 < uVar4) {
        uVar2 = param_3;
      }
      if (*(int *)(param_1 + 0x2f0) == 0) {
        if (uVar5 == 0) goto LAB_0001107e;
        memset((void *)(param_1 + 0x45c),0,0x10);
LAB_0001108a:
        FUN_000129c4(param_2,param_4,uVar2,param_1 + 0x368,(void *)(param_1 + 0x45c),0);
      }
      else {
        if (uVar5 != 0) goto LAB_0001108a;
LAB_0001107e:
        memcpy(param_4,param_2,uVar2);
      }
      if (uVar2 == uVar4) {
        *(int *)(param_1 + 0x2ec) = *(int *)(param_1 + 0x2ec) + 1;
        *(undefined4 *)(param_1 + 0x2f0) = 0;
        sVar7 = (*(int *)(iVar1 + 8) - uVar6) + uVar2;
      }
      else {
        *(uint *)(param_1 + 0x2f0) = *(int *)(param_1 + 0x2f0) + uVar2;
        sVar7 = uVar2;
      }
      if ((int)uVar2 < 0) {
        printf((char *)(DAT_0001115c + 0x110de),(char *)(DAT_00011160 + 0x110e0),0xea);
        return uVar2;
      }
      param_2 = (void *)((int)param_2 + uVar2);
      param_3 = param_3 - uVar2;
      param_4 = (void *)((int)param_4 + uVar2);
      __n = __n + sVar7;
    } while( true );
  }
  __format = (char *)(DAT_00011154 + 0x11036);
  iVar1 = DAT_00011158 + 0x11038;
  uVar3 = 0xe0;
LAB_00010fc2:
  printf(__format,iVar1,uVar3);
  return 0xffffffff;
}


// ==== FUN_00011164 @ 00011164 (size~104) ====

undefined4 FUN_00011164(int param_1)

{
  void *__s1;
  int iVar1;
  undefined4 uVar2;
  
  if (*(char *)(param_1 + 0x2e8) == '\0') {
    printf((char *)(DAT_000111cc + 0x1117a),(char *)(DAT_000111d0 + 0x11178),0xfc);
    return 0xffffffff;
  }
  if (*(int *)(param_1 + 0x2e4) != *(int *)(param_1 + 0x3c)) {
    printf((char *)(DAT_000111d4 + 0x1119a),(char *)(DAT_000111d8 + 0x11198),0x101);
    return 0xfffffffe;
  }
  __s1 = (void *)FUN_000119d0(param_1 + 0x2f8);
  iVar1 = memcmp(__s1,(void *)(param_1 + 0xc4),0x20);
  uVar2 = 0;
  if (iVar1 != 0) {
    printf((char *)(DAT_000111dc + 0x111be),(char *)(DAT_000111e0 + 0x111c0),0x108);
    uVar2 = 0xfffffffd;
  }
  return uVar2;
}


// ==== FUN_000111e4 @ 000111e4 (size~404) ====

void FUN_000111e4(char *param_1,char *param_2,undefined4 param_3,uint param_4,char *param_5)

{
  FILE *__stream;
  FILE *__stream_00;
  FILE *__s;
  void *__ptr;
  size_t sVar1;
  int *piVar2;
  char *__modes;
  void *__ptr_00;
  size_t sVar3;
  undefined1 auStack_4a0 [1140];
  int local_2c;
  
  piVar2 = *(int **)(DAT_00011378 + 0x111f4 + DAT_0001137c);
  local_2c = *piVar2;
  __modes = (char *)(DAT_00011380 + 0x111fe);
  __stream = fopen(param_1,__modes);
  if (__stream == (FILE *)0x0) {
    printf((char *)(DAT_00011384 + 0x11222),(char *)(DAT_00011388 + 0x11224),0x11,param_1);
    sVar3 = 0xffffffff;
    goto LAB_0001135c;
  }
  if (param_2 == (char *)0x0) {
    __stream_00 = (FILE *)0x0;
LAB_00011252:
    if (param_5 == (char *)0x0) {
      __s = (FILE *)0x0;
LAB_0001127c:
      if (param_4 < 0x400) {
        param_4 = 0x400;
      }
      __ptr = malloc(param_4);
      if (__ptr == (void *)0x0) {
        printf((char *)(DAT_0001139c + 0x11298),(char *)(DAT_000113a0 + 0x1129a),0x2e,param_4);
        sVar3 = 0xffffffff;
        goto LAB_0001133e;
      }
      sVar3 = FUN_00010ec4(auStack_4a0,param_3,1);
      if (sVar3 != 0) goto LAB_0001133e;
      if (__stream_00 == (FILE *)0x0) {
LAB_000112e8:
        do {
          sVar1 = fread(__ptr,1,param_4,__stream);
          __ptr_00 = __ptr;
          if (__s == (FILE *)0x0) {
            __ptr_00 = (void *)0x0;
          }
          if (sVar1 < param_4) {
            memset((void *)((int)__ptr + sVar1),0,param_4 - sVar1);
          }
          sVar3 = FUN_00010f0c(auStack_4a0,__ptr,param_4,__ptr_00,param_4);
          if ((int)sVar3 < 0) goto LAB_0001133e;
          if (__s != (FILE *)0x0) {
            fwrite(__ptr_00,1,sVar3,__s);
          }
        } while (param_4 <= sVar1);
        sVar3 = FUN_00011164(auStack_4a0);
        goto LAB_0001133e;
      }
      do {
        sVar3 = fread(__ptr,1,param_4,__stream_00);
        if (sVar3 == 0) goto LAB_000112e8;
        sVar3 = FUN_00010f0c(auStack_4a0,__ptr,sVar3,0,0);
      } while (-1 < (int)sVar3);
    }
    else {
      __s = fopen(param_5,(char *)(DAT_00011390 + 0x1125c));
      if (__s != (FILE *)0x0) goto LAB_0001127c;
      printf((char *)(DAT_00011394 + 0x1126c),(char *)(DAT_00011398 + 0x1126e),0x22,param_5);
      sVar3 = 0xffffffff;
      __ptr = (void *)0x0;
LAB_0001133e:
      if (__stream_00 == (FILE *)0x0) goto LAB_00011346;
    }
    fclose(__stream_00);
  }
  else {
    __stream_00 = fopen(param_2,__modes);
    if (__stream_00 != (FILE *)0x0) goto LAB_00011252;
    printf((char *)(DAT_0001138c + 0x11244),param_2);
    sVar3 = 0xffffffff;
    __ptr = (void *)0x0;
    __s = (FILE *)0x0;
  }
LAB_00011346:
  fclose(__stream);
  if (__s != (FILE *)0x0) {
    fclose(__s);
  }
  if (__ptr != (void *)0x0) {
    free(__ptr);
  }
LAB_0001135c:
  if (local_2c != *piVar2) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(sVar3);
  }
  return;
}


// ==== FUN_000113a4 @ 000113a4 (size~170) ====

void FUN_000113a4(void)

{
  int iVar1;
  undefined4 uVar2;
  int *piVar3;
  int local_28;
  undefined1 auStack_24 [16];
  int local_14;
  
  piVar3 = *(int **)(DAT_00011454 + 0x113ae + DAT_00011458);
  local_14 = *piVar3;
  memcpy((void *)(DAT_0001145c + 0x113c0),(void *)(DAT_00011460 + 0x113ba),0x20c);
  memcpy((void *)(DAT_00011464 + 0x113d2),(void *)(DAT_00011468 + 0x113d0),0x20c);
  memcpy((void *)(DAT_0001146c + 0x113e2),(void *)(DAT_00011470 + 0x113e0),0x20c);
  iVar1 = system((char *)(DAT_00011474 + 0x113ec));
  if (iVar1 == 0) {
    iVar1 = FUN_00012da4(DAT_00011450,0x1000,1);
    if (iVar1 == 0) {
      local_28 = iVar1;
      FUN_00014f24(auStack_24);
      FUN_00012cd4(auStack_24,0x80);
      uVar2 = FUN_00012c76(DAT_0001147c + 0x11416);
      FUN_00012d00(uVar2,DAT_00011480 + 0x11420,0x10,&local_28,0);
    }
    else {
      printf((char *)(DAT_00011478 + 0x113fc),iVar1);
    }
  }
  else {
    iVar1 = 0;
  }
  if (local_14 != *piVar3) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(iVar1);
  }
  return;
}


// ==== FUN_00011484 @ 00011484 (size~140) ====

int FUN_00011484(uint param_1,undefined4 *param_2)

{
  uint uVar1;
  int iVar2;
  undefined4 uVar3;
  
  uVar1 = system((char *)(DAT_00011520 + 0x11490));
  iVar2 = 1 - uVar1;
  if (1 < uVar1) {
    iVar2 = 0;
  }
  if (param_1 == DAT_00011510) {
    if (iVar2 == 0) {
      uVar3 = 0x20c;
      iVar2 = DAT_00011538 + 0x1150c;
      goto LAB_0001150a;
    }
  }
  else if (param_1 < DAT_00011510) {
    if (param_1 == DAT_00011514) {
      uVar3 = 0x20c;
      iVar2 = DAT_00011524 + 0x114d0;
      goto LAB_0001150a;
    }
    if (param_1 == DAT_00011518) {
      uVar3 = 0x20c;
      iVar2 = DAT_00011534 + 0x11502;
      goto LAB_0001150a;
    }
  }
  else {
    if (param_1 == DAT_0001151c) {
      uVar3 = 0x10;
      iVar2 = DAT_00011528 + 0x114d8;
      goto LAB_0001150a;
    }
    if (param_1 == DAT_0001151c + 2) {
      if (iVar2 == 0) {
        uVar3 = 0x10;
        iVar2 = DAT_00011530 + 0x114f8;
        goto LAB_0001150a;
      }
    }
    else if ((param_1 == DAT_0001151c - 0xbfe) && (iVar2 == 0)) {
      uVar3 = 0x10;
      iVar2 = DAT_0001152c + 0x114ec;
      goto LAB_0001150a;
    }
  }
  uVar3 = 0;
  iVar2 = 0;
LAB_0001150a:
  if (param_2 != (undefined4 *)0x0) {
    *param_2 = uVar3;
  }
  return iVar2;
}


// ==== FUN_0001153c @ 0001153c (size~266) ====

void FUN_0001153c(int param_1)

{
  int iVar1;
  int iVar2;
  uint uVar3;
  int iVar4;
  uint *puVar5;
  uint uVar6;
  uint uVar7;
  uint uVar8;
  uint uVar9;
  uint uVar10;
  uint local_168 [81];
  
  iVar2 = 0;
  do {
    iVar1 = param_1 + 0x10 + iVar2;
    iVar4 = iVar2 + 4;
    *(uint *)((int)local_168 + iVar2) =
         (uint)*(byte *)(iVar1 + 2) << 8 | (uint)*(byte *)(iVar1 + 1) << 0x10 |
         (uint)*(byte *)(param_1 + 0x10 + iVar2) << 0x18 | (uint)*(byte *)(iVar1 + 3);
    iVar2 = iVar4;
  } while (iVar4 != 0x40);
  iVar2 = 0;
  puVar5 = local_168;
  do {
    uVar10 = puVar5[0xd] ^ puVar5[8] ^ *(uint *)(iVar2 + (int)local_168) ^ puVar5[2];
    iVar2 = iVar2 + 4;
    puVar5[0x10] = uVar10 >> 0x1f | uVar10 << 1;
    puVar5 = puVar5 + 1;
  } while (iVar2 != 0x100);
  iVar2 = 0;
  uVar10 = *(uint *)(param_1 + 0x58);
  uVar3 = *(uint *)(param_1 + 0x5c);
  uVar7 = *(uint *)(param_1 + 0x54);
  uVar9 = *(uint *)(param_1 + 0x50);
  uVar8 = *(uint *)(param_1 + 0x60);
  while( true ) {
    uVar6 = uVar3;
    uVar3 = uVar10;
    puVar5 = local_168 + iVar2;
    if (iVar2 < 0x14) {
      uVar10 = (uVar6 ^ uVar3) & uVar7 ^ uVar6;
      iVar1 = DAT_00011648;
    }
    else if (iVar2 < 0x28) {
      uVar10 = uVar3 ^ uVar7 ^ uVar6;
      iVar1 = DAT_0001164c;
    }
    else if (iVar2 < 0x3c) {
      uVar10 = (uVar3 | uVar7) & uVar6 | uVar3 & uVar7;
      iVar1 = DAT_00011650;
    }
    else {
      uVar10 = uVar3 ^ uVar7 ^ uVar6;
      iVar1 = DAT_00011654;
    }
    iVar2 = iVar2 + 1;
    uVar8 = uVar10 + iVar1 + *puVar5 + (uVar9 >> 0x1b | uVar9 << 5) + uVar8;
    uVar10 = uVar7 >> 2 | uVar7 << 0x1e;
    if (iVar2 == 0x50) break;
    uVar7 = uVar9;
    uVar9 = uVar8;
    uVar8 = uVar6;
  }
  *(uint *)(param_1 + 0x50) = uVar8 + *(uint *)(param_1 + 0x50);
  *(uint *)(param_1 + 0x54) = uVar9 + *(uint *)(param_1 + 0x54);
  *(uint *)(param_1 + 0x58) = uVar10 + *(uint *)(param_1 + 0x58);
  *(uint *)(param_1 + 0x5c) = uVar3 + *(uint *)(param_1 + 0x5c);
  *(uint *)(param_1 + 0x60) = uVar6 + *(uint *)(param_1 + 0x60);
  return;
}


// ==== FUN_00011658 @ 00011658 (size~40) ====

void FUN_00011658(int *param_1)

{
  int iVar1;
  int iVar2;
  int iVar3;
  
  iVar1 = DAT_00011680;
  iVar3 = DAT_00011680 + -0x77777778;
  *param_1 = DAT_0001168c + 0x11664;
  param_1[0x15] = iVar3;
  iVar2 = DAT_00011688;
  iVar3 = DAT_00011684;
  param_1[0x14] = iVar1;
  param_1[0x16] = iVar3;
  param_1[0x18] = iVar2;
  param_1[0x17] = iVar3 + 0x77777778;
  param_1[2] = 0;
  param_1[3] = 0;
  return;
}


// ==== FUN_00011690 @ 00011690 (size~56) ====

void FUN_00011690(int param_1,undefined1 *param_2,uint param_3)

{
  int iVar1;
  uint uVar2;
  uint uVar3;
  undefined1 *puVar4;
  undefined1 *puVar5;
  
  uVar3 = *(uint *)(param_1 + 8);
  uVar2 = uVar3 & 0x3f;
  *(uint *)(param_1 + 8) = uVar3 + param_3;
  *(uint *)(param_1 + 0xc) =
       *(int *)(param_1 + 0xc) + ((int)param_3 >> 0x1f) + (uint)CARRY4(uVar3,param_3);
  puVar5 = param_2;
  while (puVar5 != param_2 + param_3) {
    iVar1 = param_1 + uVar2;
    puVar4 = puVar5 + 1;
    uVar2 = uVar2 + 1;
    *(undefined1 *)(iVar1 + 0x10) = *puVar5;
    puVar5 = puVar4;
    if (uVar2 == 0x40) {
      FUN_0001153c(param_1);
      uVar2 = 0;
    }
  }
  return;
}


// ==== FUN_000116c8 @ 000116c8 (size~158) ====

int FUN_000116c8(int param_1)

{
  ulonglong uVar1;
  undefined4 uVar2;
  int iVar3;
  uint uVar4;
  int iVar5;
  int iVar6;
  bool bVar7;
  ulonglong uVar8;
  undefined1 local_21;
  
  iVar3 = DAT_00011774;
  uVar1 = DAT_00011768;
  iVar6 = *(int *)(param_1 + 0xc);
  uVar4 = *(uint *)(param_1 + 8);
  iVar5 = param_1 + 0x10;
  FUN_00011690(param_1,DAT_00011770 + 0x116e4,1);
  while (uVar8 = *(ulonglong *)(param_1 + 8) & uVar1,
        (int)(uVar8 >> 0x20) != 0 || (int)uVar8 != 0x38) {
    FUN_00011690(param_1,iVar3 + 0x116fa,1);
  }
  iVar3 = 0x38;
  do {
    local_21 = __aeabi_llsr(uVar4 << 3,iVar6 << 3 | uVar4 >> 0x1d,iVar3);
    FUN_00011690(param_1,&local_21,1);
    bVar7 = iVar3 != 0;
    iVar3 = iVar3 + -8;
  } while (bVar7);
  iVar6 = 0;
  iVar3 = iVar5;
  do {
    uVar2 = *(undefined4 *)(param_1 + iVar6 + 0x50);
    *(char *)(iVar5 + iVar6) = (char)((uint)uVar2 >> 0x18);
    *(char *)(iVar3 + 1) = (char)((uint)uVar2 >> 0x10);
    iVar6 = iVar6 + 4;
    *(char *)(iVar3 + 2) = (char)((uint)uVar2 >> 8);
    *(char *)(iVar3 + 3) = (char)uVar2;
    iVar3 = iVar3 + 4;
  } while (iVar6 != 0x14);
  return iVar5;
}


// ==== FUN_00011778 @ 00011778 (size~82) ====

void FUN_00011778(undefined4 param_1,undefined4 param_2,undefined4 *param_3)

{
  undefined4 *puVar1;
  undefined4 *puVar2;
  undefined4 *puVar4;
  undefined4 *puVar3;
  int *piVar5;
  undefined1 auStack_90 [116];
  int local_1c;
  
  piVar5 = *(int **)(DAT_000117cc + 0x11784 + DAT_000117d0);
  local_1c = *piVar5;
  FUN_00011658(auStack_90);
  FUN_00011690(auStack_90,param_1,param_2);
  puVar1 = (undefined4 *)FUN_000116c8(auStack_90);
  puVar2 = param_3;
  puVar3 = puVar1;
  do {
    puVar4 = puVar3 + 1;
    *puVar2 = *puVar3;
    puVar2 = puVar2 + 1;
    puVar3 = puVar4;
  } while (puVar4 != puVar1 + 5);
  if (local_1c != *piVar5) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(param_3);
  }
  return;
}


// ==== FUN_000117d4 @ 000117d4 (size~48) ====

void FUN_000117d4(int *param_1)

{
  int iVar1;
  int iVar2;
  int iVar3;
  
  iVar2 = DAT_00011808;
  iVar1 = DAT_00011804;
  *param_1 = DAT_00011824 + 0x117dc;
  param_1[0x15] = iVar1;
  iVar3 = DAT_00011810;
  iVar1 = DAT_0001180c;
  param_1[0x14] = iVar2;
  iVar2 = DAT_00011814;
  param_1[0x16] = iVar1;
  param_1[0x18] = iVar3;
  iVar3 = DAT_0001181c;
  iVar1 = DAT_00011818;
  param_1[0x17] = iVar2;
  iVar2 = DAT_00011820;
  param_1[0x19] = iVar1;
  param_1[0x1b] = iVar3;
  param_1[0x1a] = iVar2;
  param_1[2] = 0;
  param_1[3] = 0;
  return;
}


// ==== FUN_00011828 @ 00011828 (size~416) ====

void FUN_00011828(int param_1,undefined1 *param_2,uint param_3)

{
  int *piVar1;
  int *piVar2;
  uint uVar3;
  int iVar4;
  int iVar5;
  uint uVar6;
  uint uVar7;
  int iVar8;
  uint *puVar9;
  uint uVar10;
  uint uVar11;
  uint uVar12;
  undefined1 *puVar13;
  uint uVar14;
  int iVar15;
  uint uVar16;
  uint uVar17;
  undefined1 *local_168;
  uint local_15c;
  uint local_138;
  uint local_128 [65];
  
  uVar11 = *(uint *)(param_1 + 8);
  uVar7 = uVar11 & 0x3f;
  iVar5 = DAT_000119c8 + 0x11848;
  *(uint *)(param_1 + 8) = uVar11 + param_3;
  *(uint *)(param_1 + 0xc) =
       *(int *)(param_1 + 0xc) + ((int)param_3 >> 0x1f) + (uint)CARRY4(uVar11,param_3);
  local_168 = param_2;
  while (local_168 != param_2 + param_3) {
    iVar4 = param_1 + uVar7;
    puVar13 = local_168 + 1;
    uVar7 = uVar7 + 1;
    *(undefined1 *)(iVar4 + 0x10) = *local_168;
    local_168 = puVar13;
    if (uVar7 == 0x40) {
      iVar4 = 0;
      do {
        iVar15 = param_1 + 0x10 + iVar4;
        iVar8 = iVar4 + 4;
        *(uint *)((int)local_128 + iVar4) =
             (uint)*(byte *)(iVar15 + 2) << 8 | (uint)*(byte *)(iVar15 + 1) << 0x10 |
             (uint)*(byte *)(param_1 + 0x10 + iVar4) << 0x18 | (uint)*(byte *)(iVar15 + 3);
        iVar4 = iVar8;
      } while (iVar8 != 0x40);
      puVar9 = local_128;
      iVar4 = 0;
      do {
        uVar7 = puVar9[1];
        uVar11 = puVar9[0xe];
        piVar1 = (int *)((int)local_128 + iVar4);
        iVar4 = iVar4 + 4;
        puVar9[0x10] = puVar9[9] + *piVar1 +
                       ((uVar7 >> 7 | uVar7 << 0x19) ^ (uVar7 >> 0x12 | uVar7 << 0xe) ^ uVar7 >> 3)
                       + ((uVar11 >> 0x11 | uVar11 << 0xf) ^ (uVar11 >> 0x13 | uVar11 << 0xd) ^
                         uVar11 >> 10);
        puVar9 = puVar9 + 1;
      } while (iVar4 != 0xc0);
      iVar4 = 0;
      uVar7 = *(uint *)(param_1 + 0x50);
      uVar11 = *(uint *)(param_1 + 0x60);
      uVar3 = *(uint *)(param_1 + 0x58);
      uVar14 = *(uint *)(param_1 + 0x54);
      uVar10 = *(uint *)(param_1 + 100);
      uVar16 = *(uint *)(param_1 + 0x68);
      local_15c = *(uint *)(param_1 + 0x5c);
      local_138 = *(uint *)(param_1 + 0x6c);
      while( true ) {
        uVar17 = uVar16;
        uVar16 = uVar10;
        uVar12 = uVar3;
        uVar10 = uVar11;
        uVar6 = uVar7;
        piVar2 = (int *)((int)local_128 + iVar4);
        piVar1 = (int *)(iVar4 + iVar5);
        iVar4 = iVar4 + 4;
        iVar8 = *piVar2 + *piVar1 +
                ((uVar10 >> 6 | uVar10 << 0x1a) ^ (uVar10 >> 0xb | uVar10 << 0x15) ^
                (uVar10 >> 0x19 | uVar10 << 7)) + (uVar17 & ~uVar10 ^ uVar16 & uVar10) + local_138;
        uVar11 = local_15c + iVar8;
        uVar7 = ((uVar14 ^ uVar12) & uVar6 ^ uVar12 & uVar14) +
                ((uVar6 >> 2 | uVar6 << 0x1e) ^ (uVar6 >> 0xd | uVar6 << 0x13) ^
                (uVar6 >> 0x16 | uVar6 << 10)) + iVar8;
        if (iVar4 == 0x100) break;
        uVar3 = uVar14;
        uVar14 = uVar6;
        local_15c = uVar12;
        local_138 = uVar17;
      }
      *(uint *)(param_1 + 0x50) = uVar7 + *(uint *)(param_1 + 0x50);
      *(uint *)(param_1 + 0x5c) = uVar12 + *(uint *)(param_1 + 0x5c);
      *(uint *)(param_1 + 0x58) = uVar14 + *(uint *)(param_1 + 0x58);
      *(uint *)(param_1 + 0x60) = uVar11 + *(uint *)(param_1 + 0x60);
      *(uint *)(param_1 + 0x54) = uVar6 + *(uint *)(param_1 + 0x54);
      *(uint *)(param_1 + 100) = uVar10 + *(uint *)(param_1 + 100);
      *(uint *)(param_1 + 0x68) = uVar16 + *(uint *)(param_1 + 0x68);
      *(uint *)(param_1 + 0x6c) = uVar17 + *(uint *)(param_1 + 0x6c);
      uVar7 = 0;
    }
  }
  return;
}


// ==== FUN_000119d0 @ 000119d0 (size~156) ====

int FUN_000119d0(int param_1)

{
  ulonglong uVar1;
  undefined4 uVar2;
  uint uVar3;
  int iVar4;
  int iVar5;
  int iVar6;
  bool bVar7;
  ulonglong uVar8;
  undefined1 local_21;
  
  iVar4 = DAT_00011a7c;
  uVar1 = DAT_00011a70;
  iVar6 = *(int *)(param_1 + 0xc);
  uVar3 = *(uint *)(param_1 + 8);
  iVar5 = param_1 + 0x10;
  FUN_00011828(param_1,DAT_00011a78 + 0x119ec,1);
  while (uVar8 = *(ulonglong *)(param_1 + 8) & uVar1,
        (int)(uVar8 >> 0x20) != 0 || (int)uVar8 != 0x38) {
    FUN_00011828(param_1,iVar4 + 0x11a02,1);
  }
  iVar4 = 0x38;
  do {
    local_21 = __aeabi_llsr(uVar3 << 3,iVar6 << 3 | uVar3 >> 0x1d,iVar4);
    FUN_00011828(param_1,&local_21,1);
    bVar7 = iVar4 != 0;
    iVar4 = iVar4 + -8;
  } while (bVar7);
  iVar4 = 0;
  do {
    uVar2 = *(undefined4 *)(param_1 + iVar4 + 0x50);
    *(char *)(iVar5 + iVar4) = (char)((uint)uVar2 >> 0x18);
    iVar6 = iVar5 + iVar4;
    iVar4 = iVar4 + 4;
    *(char *)(iVar6 + 1) = (char)((uint)uVar2 >> 0x10);
    *(char *)(iVar6 + 2) = (char)((uint)uVar2 >> 8);
    *(char *)(iVar6 + 3) = (char)uVar2;
  } while (iVar4 != 0x20);
  return iVar5;
}


// ==== FUN_00011a80 @ 00011a80 (size~82) ====

void FUN_00011a80(undefined4 param_1,undefined4 param_2,undefined4 *param_3)

{
  undefined4 *puVar1;
  undefined4 *puVar2;
  undefined4 *puVar4;
  undefined4 *puVar3;
  int *piVar5;
  undefined1 auStack_90 [116];
  int local_1c;
  
  piVar5 = *(int **)(DAT_00011ad4 + 0x11a8c + DAT_00011ad8);
  local_1c = *piVar5;
  FUN_000117d4(auStack_90);
  FUN_00011828(auStack_90,param_1,param_2);
  puVar1 = (undefined4 *)FUN_000119d0(auStack_90);
  puVar2 = param_3;
  puVar3 = puVar1;
  do {
    puVar4 = puVar3 + 1;
    *puVar2 = *puVar3;
    puVar2 = puVar2 + 1;
    puVar3 = puVar4;
  } while (puVar4 != puVar1 + 8);
  if (local_1c != *piVar5) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(param_3);
  }
  return;
}


// ==== FUN_00011adc @ 00011adc (size~48) ====

void FUN_00011adc(int *param_1,uint *param_2)

{
  uint uVar1;
  int iVar2;
  uint uVar3;
  int iVar4;
  
  uVar1 = 0;
  iVar2 = 0;
  for (iVar4 = 0; iVar4 < *param_1; iVar4 = iVar4 + 1) {
    uVar3 = uVar1 + *param_2;
    uVar1 = (iVar2 + (uint)CARRY4(uVar1,*param_2)) - (uint)(uVar3 < (uint)param_1[iVar4 + 2]);
    *param_2 = uVar3 - param_1[iVar4 + 2];
    iVar2 = (int)uVar1 >> 0x1f;
    param_2 = param_2 + 1;
  }
  return;
}


// ==== FUN_00011b10 @ 00011b10 (size~268) ====

void FUN_00011b10(int *param_1,uint *param_2,int param_3,uint *param_4)

{
  longlong lVar1;
  ulonglong uVar2;
  ulonglong uVar3;
  uint *puVar4;
  uint uVar5;
  int iVar6;
  uint uVar7;
  uint *puVar8;
  uint uVar9;
  uint uVar10;
  uint uVar11;
  int local_64;
  
  for (iVar6 = 0; uVar3 = DAT_00011c20, iVar6 < *param_1; iVar6 = iVar6 + 1) {
    param_2[iVar6] = 0;
  }
  for (local_64 = 0; local_64 < *param_1; local_64 = local_64 + 1) {
    uVar11 = *(uint *)(param_3 + local_64 * 4);
    lVar1 = (ulonglong)*param_4 * (ulonglong)uVar11 + (ulonglong)*param_2;
    uVar9 = (uint)lVar1;
    uVar10 = (uint)((ulonglong)lVar1 >> 0x20);
    uVar7 = uVar9 * param_1[1];
    uVar9 = (uint)((ulonglong)(uint)param_1[2] * (ulonglong)uVar7 +
                   CONCAT44(uVar10 & (uint)(uVar3 >> 0x20),uVar9 & (uint)uVar3) >> 0x20);
    puVar4 = param_2;
    puVar8 = param_4;
    for (iVar6 = 1; iVar6 < *param_1; iVar6 = iVar6 + 1) {
      uVar5 = puVar4[1];
      puVar8 = puVar8 + 1;
      uVar2 = (ulonglong)uVar11 * (ulonglong)*puVar8 +
              (ulonglong)CONCAT14(CARRY4(uVar10,uVar5),uVar10 + uVar5);
      uVar10 = (uint)(uVar2 >> 0x20);
      lVar1 = (ulonglong)uVar7 * (ulonglong)(uint)param_1[iVar6 + 2] +
              (((ulonglong)uVar10 << 0x20) + (uVar2 & 0xffffffff) & uVar3) + (ulonglong)uVar9;
      uVar9 = (uint)((ulonglong)lVar1 >> 0x20);
      *puVar4 = (uint)lVar1;
      puVar4 = puVar4 + 1;
    }
    param_2[iVar6 + -1] = uVar9 + uVar10;
    if (CARRY4(uVar9,uVar10)) {
      FUN_00011adc(param_1,param_2);
    }
  }
  return;
}


// ==== FUN_00011c28 @ 00011c28 (size~510) ====

void FUN_00011c28(int *param_1,int param_2,int param_3,int param_4,int param_5)

{
  byte *pbVar1;
  byte *pbVar2;
  byte *pbVar3;
  byte bVar4;
  int iVar5;
  undefined4 *puVar6;
  undefined4 uVar7;
  byte *pbVar8;
  int iVar9;
  int iVar10;
  int iVar11;
  int *piVar12;
  undefined1 *puVar13;
  uint uVar14;
  uint local_424 [64];
  undefined1 auStack_324 [256];
  undefined1 auStack_224 [256];
  byte local_124 [256];
  int local_24;
  
  piVar12 = *(int **)(DAT_00011e28 + 0x11c38 + DAT_00011e2c);
  local_24 = *piVar12;
  if ((((*param_1 == 0x40) && (param_3 == 0x100)) && ((param_5 == 0x14 || (param_5 == 0x20)))) &&
     ((iVar10 = param_1[0x82], iVar10 == 3 || (iVar10 == 0x10001)))) {
    iVar9 = 0;
    do {
      local_124[iVar9] = *(byte *)(param_2 + iVar9);
      iVar9 = iVar9 + 1;
    } while (iVar9 != 0x100);
    pbVar8 = local_124 + 0xfc;
    iVar9 = 0;
    do {
      pbVar3 = pbVar8 + 1;
      bVar4 = *pbVar8;
      pbVar1 = pbVar8 + 3;
      pbVar2 = pbVar8 + 2;
      pbVar8 = pbVar8 + -4;
      *(uint *)(iVar9 + (int)local_424) =
           (uint)*pbVar3 << 0x10 | (uint)bVar4 << 0x18 | (uint)*pbVar1 | (uint)*pbVar2 << 8;
      iVar9 = iVar9 + 4;
    } while (iVar9 != 0x100);
    if (iVar10 == 0x10001) {
      FUN_00011b10(param_1,auStack_324,local_424,param_1 + 0x42);
      iVar10 = 8;
      do {
        FUN_00011b10(param_1,auStack_224,auStack_324,auStack_324);
        FUN_00011b10(param_1,auStack_324,auStack_224,auStack_224);
        iVar10 = iVar10 + -1;
      } while (iVar10 != 0);
      FUN_00011b10(param_1,auStack_224,auStack_324,local_424);
      puVar13 = auStack_224;
    }
    else if (iVar10 == 3) {
      FUN_00011b10(param_1,auStack_324,local_424,param_1 + 0x42);
      FUN_00011b10(param_1,auStack_224,auStack_324,auStack_324);
      FUN_00011b10(param_1,auStack_324,auStack_224,local_424);
      puVar13 = auStack_324;
    }
    else {
      puVar13 = (undefined1 *)0x0;
    }
    iVar11 = *param_1;
    iVar9 = 0;
    iVar10 = iVar11 * 4;
    do {
      if (iVar11 == 0) break;
      iVar5 = iVar9 + iVar10;
      uVar14 = *(uint *)((int)param_1 + iVar9 + iVar10 + 4);
      iVar11 = iVar11 + -1;
      if (*(uint *)(puVar13 + iVar5 + -4) < uVar14) goto LAB_00011d68;
      iVar9 = iVar9 + -4;
    } while (*(uint *)(puVar13 + iVar5 + -4) <= uVar14);
    FUN_00011adc(param_1,puVar13);
LAB_00011d68:
    iVar10 = *param_1;
    pbVar8 = local_124;
    puVar6 = (undefined4 *)(puVar13 + iVar10 * 4);
    while( true ) {
      pbVar8 = pbVar8 + 4;
      iVar10 = iVar10 + -1;
      if (iVar10 < 0) break;
      puVar6 = puVar6 + -1;
      uVar7 = *puVar6;
      pbVar8[-4] = (byte)((uint)uVar7 >> 0x18);
      pbVar8[-3] = (byte)((uint)uVar7 >> 0x10);
      pbVar8[-2] = (byte)((uint)uVar7 >> 8);
      pbVar8[-1] = (byte)uVar7;
    }
    iVar10 = 0x100 - param_5;
    param_4 = param_4 - iVar10;
    for (; iVar10 < 0x100; iVar10 = iVar10 + 1) {
      local_124[iVar10] = *(byte *)(param_4 + iVar10) ^ local_124[iVar10];
    }
    if (param_5 == 0x14) {
      FUN_00011778(local_124,0x100,local_124);
      iVar10 = DAT_00011e30 + 0x11dd2;
    }
    else {
      if (param_5 != 0x20) goto LAB_00011e00;
      FUN_00011a80(local_124,0x100,local_124);
      iVar10 = DAT_00011e34 + 0x11de4;
    }
    for (iVar9 = 0; iVar9 < param_5; iVar9 = iVar9 + 1) {
      if (local_124[iVar9] != *(byte *)(iVar10 + iVar9)) goto LAB_00011e00;
    }
    uVar7 = 1;
  }
  else {
LAB_00011e00:
    uVar7 = 0;
  }
  if (local_24 != *piVar12) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(uVar7);
  }
  return;
}


// ==== FUN_00011e38 @ 00011e38 (size~704) ====

undefined4 FUN_00011e38(byte *param_1,int param_2,uint *param_3)

{
  int iVar1;
  int iVar2;
  uint uVar3;
  uint uVar4;
  int iVar5;
  uint uVar6;
  
  if ((param_1 == (byte *)0x0) || (param_3 == (uint *)0x0)) {
    return 0xffffffff;
  }
  if (((param_2 != 0x80) && (param_2 != 0xc0)) && (param_2 != 0x100)) {
    return 0xfffffffe;
  }
  if (param_2 == 0x80) {
    uVar3 = 10;
  }
  else if (param_2 == 0xc0) {
    uVar3 = 0xc;
  }
  else {
    uVar3 = 0xe;
  }
  param_3[0x3c] = uVar3;
  *param_3 = ((uint)param_1[1] << 0x10 | (uint)*param_1 << 0x18) ^ (uint)param_1[3] |
             (uint)param_1[2] << 8;
  param_3[1] = ((uint)param_1[5] << 0x10 | (uint)param_1[4] << 0x18) ^ (uint)param_1[7] |
               (uint)param_1[6] << 8;
  param_3[2] = ((uint)param_1[9] << 0x10 | (uint)param_1[8] << 0x18) ^ (uint)param_1[0xb] |
               (uint)param_1[10] << 8;
  param_3[3] = ((uint)param_1[0xd] << 0x10 | (uint)param_1[0xc] << 0x18) ^ (uint)param_1[0xf] |
               (uint)param_1[0xe] << 8;
  if (param_2 == 0x80) {
    iVar2 = 0;
    iVar5 = DAT_000120f8 + 0x11ee6;
    iVar1 = DAT_000120fc + 0x11ee8;
    while( true ) {
      uVar3 = param_3[3];
      uVar4 = *(uint *)(iVar2 + iVar5) ^ *param_3 ^ *(uint *)(iVar1 + (uVar3 & 0xff) * 4) & 0xff00 ^
              (uint)*(byte *)(iVar1 + (uVar3 >> 0x18) * 4) ^
              *(uint *)(iVar1 + ((uVar3 & 0xffffff) >> 0x10) * 4) & 0xff000000 ^
              *(uint *)(iVar1 + ((uVar3 & 0xffff) >> 8) * 4) & 0xff0000;
      param_3[4] = uVar4;
      uVar4 = uVar4 ^ param_3[1];
      param_3[5] = uVar4;
      iVar2 = iVar2 + 4;
      uVar4 = uVar4 ^ param_3[2];
      param_3[6] = uVar4;
      param_3[7] = uVar3 ^ uVar4;
      if (iVar2 == 0x28) break;
      param_3 = param_3 + 4;
    }
  }
  else {
    param_3[4] = ((uint)param_1[0x11] << 0x10 | (uint)param_1[0x10] << 0x18) ^ (uint)param_1[0x13] |
                 (uint)param_1[0x12] << 8;
    param_3[5] = ((uint)param_1[0x15] << 0x10 | (uint)param_1[0x14] << 0x18) ^ (uint)param_1[0x17] |
                 (uint)param_1[0x16] << 8;
    if (param_2 == 0xc0) {
      iVar2 = 0;
      iVar5 = DAT_00012100 + 0x11f88;
      iVar1 = DAT_00012104 + 0x11f8a;
      while( true ) {
        uVar3 = param_3[5];
        uVar4 = *(uint *)(iVar2 + iVar5) ^ *param_3 ^ *(uint *)(iVar1 + (uVar3 & 0xff) * 4) & 0xff00
                ^ (uint)*(byte *)(iVar1 + (uVar3 >> 0x18) * 4) ^
                *(uint *)(iVar1 + ((uVar3 & 0xffffff) >> 0x10) * 4) & 0xff000000 ^
                *(uint *)(iVar1 + ((uVar3 & 0xffff) >> 8) * 4) & 0xff0000;
        param_3[6] = uVar4;
        uVar4 = uVar4 ^ param_3[1];
        param_3[7] = uVar4;
        uVar4 = uVar4 ^ param_3[2];
        iVar2 = iVar2 + 4;
        param_3[8] = uVar4;
        uVar4 = uVar4 ^ param_3[3];
        param_3[9] = uVar4;
        if (iVar2 == 0x20) break;
        uVar4 = uVar4 ^ param_3[4];
        param_3[10] = uVar4;
        param_3[0xb] = uVar3 ^ uVar4;
        param_3 = param_3 + 6;
      }
    }
    else {
      param_3[6] = ((uint)param_1[0x19] << 0x10 | (uint)param_1[0x18] << 0x18) ^ (uint)param_1[0x1b]
                   | (uint)param_1[0x1a] << 8;
      param_3[7] = ((uint)param_1[0x1d] << 0x10 | (uint)param_1[0x1c] << 0x18) ^ (uint)param_1[0x1f]
                   | (uint)param_1[0x1e] << 8;
      if (param_2 == 0x100) {
        iVar2 = 0;
        iVar5 = DAT_00012108 + 0x12038;
        iVar1 = DAT_0001210c + 0x1203a;
        while( true ) {
          uVar4 = param_3[7];
          uVar3 = *(uint *)(iVar2 + iVar5) ^ *param_3 ^
                  *(uint *)(iVar1 + (uVar4 & 0xff) * 4) & 0xff00 ^
                  (uint)*(byte *)(iVar1 + (uVar4 >> 0x18) * 4) ^
                  *(uint *)(iVar1 + ((uVar4 & 0xffffff) >> 0x10) * 4) & 0xff000000 ^
                  *(uint *)(iVar1 + ((uVar4 & 0xffff) >> 8) * 4) & 0xff0000;
          param_3[8] = uVar3;
          uVar3 = uVar3 ^ param_3[1];
          param_3[9] = uVar3;
          uVar3 = uVar3 ^ param_3[2];
          iVar2 = iVar2 + 4;
          param_3[10] = uVar3;
          uVar3 = uVar3 ^ param_3[3];
          param_3[0xb] = uVar3;
          if (iVar2 == 0x1c) break;
          uVar3 = *(uint *)(iVar1 + (uVar3 >> 0x18) * 4) & 0xff000000 ^
                  (uint)*(byte *)(iVar1 + (uVar3 & 0xff) * 4) ^ param_3[4] ^
                  *(uint *)(iVar1 + ((uVar3 & 0xffffff) >> 0x10) * 4) & 0xff0000 ^
                  *(uint *)(iVar1 + ((uVar3 & 0xffff) >> 8) * 4) & 0xff00;
          uVar6 = uVar3 ^ param_3[5];
          param_3[0xc] = uVar3;
          param_3[0xd] = uVar6;
          uVar6 = uVar6 ^ param_3[6];
          param_3[0xe] = uVar6;
          param_3[0xf] = uVar4 ^ uVar6;
          param_3 = param_3 + 8;
        }
      }
    }
  }
  return 0;
}


// ==== FUN_00012110 @ 00012110 (size~398) ====

int FUN_00012110(undefined4 param_1,undefined4 param_2,uint *param_3)

{
  int iVar1;
  uint *puVar2;
  int iVar3;
  uint uVar4;
  uint *puVar5;
  int iVar6;
  int iVar7;
  int iVar8;
  uint uVar9;
  int iVar10;
  
  iVar1 = FUN_00011e38();
  if (-1 < iVar1) {
    uVar4 = param_3[0x3c];
    iVar1 = 0;
    puVar2 = param_3;
    puVar5 = param_3 + uVar4 * 4;
    while( true ) {
      if ((int)(uVar4 * 4 - iVar1) <= iVar1) break;
      uVar9 = *puVar2;
      iVar1 = iVar1 + 4;
      *puVar2 = *puVar5;
      *puVar5 = uVar9;
      uVar9 = puVar2[1];
      puVar2[1] = puVar5[1];
      puVar5[1] = uVar9;
      uVar9 = puVar2[2];
      puVar2[2] = puVar5[2];
      puVar5[2] = uVar9;
      uVar9 = puVar2[3];
      puVar2[3] = puVar5[3];
      puVar5[3] = uVar9;
      puVar2 = puVar2 + 4;
      puVar5 = puVar5 + -4;
    }
    iVar3 = DAT_000122a0 + 0x12180;
    iVar6 = DAT_000122a4 + 0x12182;
    iVar1 = DAT_000122a8 + 0x12184;
    iVar7 = DAT_000122ac + 0x12186;
    iVar8 = DAT_000122b0 + 0x12188;
    puVar2 = param_3;
    for (iVar10 = 1; iVar10 < (int)param_3[0x3c]; iVar10 = iVar10 + 1) {
      puVar5 = puVar2 + 4;
      uVar4 = *puVar5;
      *puVar5 = *(uint *)(iVar3 + (uint)*(byte *)(iVar6 + (uVar4 & 0xff) * 4) * 4) ^
                *(uint *)(iVar1 + (uint)*(byte *)(iVar6 + (uVar4 >> 0x18) * 4) * 4) ^
                *(uint *)(iVar7 + (uint)*(byte *)(iVar6 + ((uVar4 & 0xffffff) >> 0x10) * 4) * 4) ^
                *(uint *)(iVar8 + (uint)*(byte *)(iVar6 + ((uVar4 & 0xffff) >> 8) * 4) * 4);
      uVar4 = puVar2[5];
      puVar2[5] = *(uint *)(iVar3 + (uint)*(byte *)(iVar6 + (uVar4 & 0xff) * 4) * 4) ^
                  *(uint *)(iVar1 + (uint)*(byte *)(iVar6 + (uVar4 >> 0x18) * 4) * 4) ^
                  *(uint *)(iVar7 + (uint)*(byte *)(iVar6 + ((uVar4 & 0xffffff) >> 0x10) * 4) * 4) ^
                  *(uint *)(iVar8 + (uint)*(byte *)(iVar6 + ((uVar4 & 0xffff) >> 8) * 4) * 4);
      uVar4 = puVar2[6];
      puVar2[6] = *(uint *)(iVar3 + (uint)*(byte *)(iVar6 + (uVar4 & 0xff) * 4) * 4) ^
                  *(uint *)(iVar1 + (uint)*(byte *)(iVar6 + (uVar4 >> 0x18) * 4) * 4) ^
                  *(uint *)(iVar7 + (uint)*(byte *)(iVar6 + ((uVar4 & 0xffffff) >> 0x10) * 4) * 4) ^
                  *(uint *)(iVar8 + (uint)*(byte *)(iVar6 + ((uVar4 & 0xffff) >> 8) * 4) * 4);
      uVar4 = puVar2[7];
      puVar2[7] = *(uint *)(iVar3 + (uint)*(byte *)(iVar6 + (uVar4 & 0xff) * 4) * 4) ^
                  *(uint *)(iVar1 + (uint)*(byte *)(iVar6 + (uVar4 >> 0x18) * 4) * 4) ^
                  *(uint *)(iVar7 + (uint)*(byte *)(iVar6 + ((uVar4 & 0xffffff) >> 0x10) * 4) * 4) ^
                  *(uint *)(iVar8 + (uint)*(byte *)(iVar6 + ((uVar4 & 0xffff) >> 8) * 4) * 4);
      puVar2 = puVar5;
    }
    iVar1 = 0;
  }
  return iVar1;
}


// ==== FUN_000122b4 @ 000122b4 (size~880) ====

void FUN_000122b4(byte *param_1,undefined1 *param_2,uint *param_3)

{
  byte bVar1;
  uint uVar2;
  undefined4 uVar3;
  uint *puVar4;
  uint uVar5;
  int iVar6;
  int iVar7;
  uint uVar8;
  undefined4 uVar9;
  uint uVar10;
  uint uVar11;
  int iVar12;
  int iVar13;
  int iVar14;
  uint uVar15;
  uint local_38;
  uint local_34;
  int local_30;
  
  local_38 = (((uint)param_1[1] << 0x10 | (uint)*param_1 << 0x18) ^ (uint)param_1[3] |
             (uint)param_1[2] << 8) ^ *param_3;
  local_34 = (((uint)param_1[5] << 0x10 | (uint)param_1[4] << 0x18) ^ (uint)param_1[7] |
             (uint)param_1[6] << 8) ^ param_3[1];
  uVar8 = (((uint)param_1[9] << 0x10 | (uint)param_1[8] << 0x18) ^ (uint)param_1[0xb] |
          (uint)param_1[10] << 8) ^ param_3[2];
  uVar11 = (((uint)param_1[0xd] << 0x10 | (uint)param_1[0xc] << 0x18) ^ (uint)param_1[0xf] |
           (uint)param_1[0xe] << 8) ^ param_3[3];
  iVar6 = (int)param_3[0x3c] >> 1;
  iVar14 = DAT_00012624 + 0x1235a;
  iVar7 = DAT_00012628 + 0x1235c;
  iVar12 = DAT_0001262c + 0x1235e;
  iVar13 = DAT_00012630 + 0x12360;
  puVar4 = param_3;
  local_30 = iVar6;
  while( true ) {
    uVar10 = *(uint *)(iVar14 + (local_38 >> 0x18) * 4) ^ *(uint *)(iVar7 + (uVar11 & 0xff) * 4) ^
             puVar4[4] ^ *(uint *)(iVar12 + ((local_34 & 0xffffff) >> 0x10) * 4) ^
             *(uint *)(iVar13 + ((uVar8 & 0xffff) >> 8) * 4);
    uVar2 = *(uint *)(iVar14 + (local_34 >> 0x18) * 4) ^ *(uint *)(iVar7 + (local_38 & 0xff) * 4) ^
            puVar4[5] ^ *(uint *)(iVar12 + ((uVar8 & 0xffffff) >> 0x10) * 4) ^
            *(uint *)(iVar13 + ((uVar11 & 0xffff) >> 8) * 4);
    uVar5 = *(uint *)(iVar13 + ((local_38 & 0xffff) >> 8) * 4) ^
            puVar4[6] ^
            *(uint *)(iVar7 + (local_34 & 0xff) * 4) ^ *(uint *)(iVar14 + (uVar8 >> 0x18) * 4) ^
            *(uint *)(iVar12 + ((uVar11 & 0xffffff) >> 0x10) * 4);
    uVar11 = *(uint *)(iVar14 + (uVar11 >> 0x18) * 4) ^ *(uint *)(iVar7 + (uVar8 & 0xff) * 4) ^
             puVar4[7] ^ *(uint *)(iVar12 + ((local_38 & 0xffffff) >> 0x10) * 4) ^
             *(uint *)(iVar13 + ((local_34 & 0xffff) >> 8) * 4);
    local_30 = local_30 + -1;
    if (local_30 == 0) break;
    local_38 = *(uint *)(iVar14 + (uVar10 >> 0x18) * 4) ^ *(uint *)(iVar7 + (uVar11 & 0xff) * 4) ^
               puVar4[8] ^ *(uint *)(iVar12 + ((uVar2 & 0xffffff) >> 0x10) * 4) ^
               *(uint *)(iVar13 + ((uVar5 & 0xffff) >> 8) * 4);
    local_34 = *(uint *)(iVar14 + (uVar2 >> 0x18) * 4) ^ *(uint *)(iVar7 + (uVar10 & 0xff) * 4) ^
               puVar4[9] ^ *(uint *)(iVar12 + ((uVar5 & 0xffffff) >> 0x10) * 4) ^
               *(uint *)(iVar13 + ((uVar11 & 0xffff) >> 8) * 4);
    uVar8 = *(uint *)(iVar14 + (uVar5 >> 0x18) * 4) ^ *(uint *)(iVar7 + (uVar2 & 0xff) * 4) ^
            puVar4[10] ^ *(uint *)(iVar12 + ((uVar11 & 0xffffff) >> 0x10) * 4) ^
            *(uint *)(iVar13 + ((uVar10 & 0xffff) >> 8) * 4);
    uVar11 = *(uint *)(iVar14 + (uVar11 >> 0x18) * 4) ^ *(uint *)(iVar7 + (uVar5 & 0xff) * 4) ^
             puVar4[0xb] ^ *(uint *)(iVar12 + ((uVar10 & 0xffffff) >> 0x10) * 4) ^
             *(uint *)(iVar13 + ((uVar2 & 0xffff) >> 8) * 4);
    puVar4 = puVar4 + 8;
  }
  iVar7 = DAT_00012634 + 75000;
  uVar8 = param_3[iVar6 * 8];
  uVar15 = *(uint *)(iVar7 + (uVar10 >> 0x18) * 4) & 0xff000000 ^
           (uint)*(byte *)(iVar7 + (uVar11 & 0xff) * 4) ^ uVar8;
  uVar3 = *(undefined4 *)(iVar7 + ((uVar2 & 0xffffff) >> 0x10) * 4);
  uVar9 = *(undefined4 *)(iVar7 + ((uVar5 & 0xffff) >> 8) * 4);
  *param_2 = (char)(uVar15 >> 0x18);
  param_2[1] = (byte)(uVar8 >> 0x10) ^ (byte)((uint)uVar3 >> 0x10);
  param_2[3] = (char)uVar15;
  param_2[2] = (byte)(uVar8 >> 8) ^ (byte)((uint)uVar9 >> 8);
  uVar8 = param_3[iVar6 * 8 + 1];
  uVar15 = *(uint *)(iVar7 + (uVar2 >> 0x18) * 4) & 0xff000000 ^
           (uint)*(byte *)(iVar7 + (uVar10 & 0xff) * 4) ^ uVar8;
  uVar3 = *(undefined4 *)(iVar7 + ((uVar5 & 0xffffff) >> 0x10) * 4);
  uVar9 = *(undefined4 *)(iVar7 + ((uVar11 & 0xffff) >> 8) * 4);
  param_2[4] = (char)(uVar15 >> 0x18);
  param_2[5] = (byte)(uVar8 >> 0x10) ^ (byte)((uint)uVar3 >> 0x10);
  param_2[7] = (char)uVar15;
  param_2[6] = (byte)(uVar8 >> 8) ^ (byte)((uint)uVar9 >> 8);
  uVar8 = param_3[iVar6 * 8 + 2];
  uVar15 = *(uint *)(iVar7 + (uVar5 >> 0x18) * 4) & 0xff000000 ^
           (uint)*(byte *)(iVar7 + (uVar2 & 0xff) * 4) ^ uVar8;
  uVar3 = *(undefined4 *)(iVar7 + ((uVar11 & 0xffffff) >> 0x10) * 4);
  uVar9 = *(undefined4 *)(iVar7 + ((uVar10 & 0xffff) >> 8) * 4);
  param_2[8] = (char)(uVar15 >> 0x18);
  param_2[9] = (byte)(uVar8 >> 0x10) ^ (byte)((uint)uVar3 >> 0x10);
  param_2[0xb] = (char)uVar15;
  uVar11 = *(uint *)(iVar7 + (uVar11 >> 0x18) * 4);
  bVar1 = *(byte *)(iVar7 + (uVar5 & 0xff) * 4);
  param_2[10] = (byte)(uVar8 >> 8) ^ (byte)((uint)uVar9 >> 8);
  uVar8 = param_3[iVar6 * 8 + 3];
  uVar11 = uVar11 & 0xff000000 ^ (uint)bVar1 ^ uVar8;
  uVar9 = *(undefined4 *)(iVar7 + ((uVar10 & 0xffffff) >> 0x10) * 4);
  uVar3 = *(undefined4 *)(iVar7 + ((uVar2 & 0xffff) >> 8) * 4);
  param_2[0xc] = (char)(uVar11 >> 0x18);
  param_2[0xd] = (byte)(uVar8 >> 0x10) ^ (byte)((uint)uVar9 >> 0x10);
  param_2[0xe] = (byte)(uVar8 >> 8) ^ (byte)((uint)uVar3 >> 8);
  param_2[0xf] = (char)uVar11;
  return;
}


// ==== FUN_00012638 @ 00012638 (size~886) ====

void FUN_00012638(byte *param_1,undefined1 *param_2,uint *param_3)

{
  uint uVar1;
  uint uVar2;
  undefined4 uVar3;
  uint *puVar4;
  uint uVar5;
  uint uVar6;
  int iVar7;
  int iVar8;
  undefined4 uVar9;
  uint uVar10;
  int iVar11;
  int iVar12;
  int iVar13;
  uint uVar14;
  uint local_40;
  uint local_38;
  uint local_34;
  int local_30;
  
  local_38 = (((uint)param_1[1] << 0x10 | (uint)*param_1 << 0x18) ^ (uint)param_1[3] |
             (uint)param_1[2] << 8) ^ *param_3;
  local_34 = (((uint)param_1[5] << 0x10 | (uint)param_1[4] << 0x18) ^ (uint)param_1[7] |
             (uint)param_1[6] << 8) ^ param_3[1];
  local_40 = (((uint)param_1[9] << 0x10 | (uint)param_1[8] << 0x18) ^ (uint)param_1[0xb] |
             (uint)param_1[10] << 8) ^ param_3[2];
  iVar8 = (int)param_3[0x3c] >> 1;
  uVar6 = (((uint)param_1[0xd] << 0x10 | (uint)param_1[0xc] << 0x18) ^ (uint)param_1[0xf] |
          (uint)param_1[0xe] << 8) ^ param_3[3];
  iVar13 = DAT_000129b0 + 0x126de;
  iVar7 = DAT_000129b4 + 0x126e0;
  iVar11 = DAT_000129b8 + 0x126e2;
  iVar12 = DAT_000129bc + 0x126e4;
  puVar4 = param_3;
  local_30 = iVar8;
  while( true ) {
    uVar10 = *(uint *)(iVar13 + (local_38 >> 0x18) * 4) ^ *(uint *)(iVar7 + (local_34 & 0xff) * 4) ^
             puVar4[4] ^ *(uint *)(iVar11 + ((uVar6 & 0xffffff) >> 0x10) * 4) ^
             *(uint *)(iVar12 + ((local_40 & 0xffff) >> 8) * 4);
    uVar1 = puVar4[5] ^
            *(uint *)(iVar13 + (local_34 >> 0x18) * 4) ^ *(uint *)(iVar7 + (local_40 & 0xff) * 4) ^
            *(uint *)(iVar11 + ((local_38 & 0xffffff) >> 0x10) * 4) ^
            *(uint *)(iVar12 + ((uVar6 & 0xffff) >> 8) * 4);
    uVar5 = *(uint *)(iVar12 + ((local_38 & 0xffff) >> 8) * 4) ^
            *(uint *)(iVar13 + (local_40 >> 0x18) * 4) ^ *(uint *)(iVar7 + (uVar6 & 0xff) * 4) ^
            puVar4[6] ^ *(uint *)(iVar11 + ((local_34 & 0xffffff) >> 0x10) * 4);
    uVar6 = puVar4[7] ^
            *(uint *)(iVar13 + (uVar6 >> 0x18) * 4) ^ *(uint *)(iVar7 + (local_38 & 0xff) * 4) ^
            *(uint *)(iVar11 + ((local_40 & 0xffffff) >> 0x10) * 4) ^
            *(uint *)(iVar12 + ((local_34 & 0xffff) >> 8) * 4);
    local_30 = local_30 + -1;
    if (local_30 == 0) break;
    local_38 = *(uint *)(iVar13 + (uVar10 >> 0x18) * 4) ^ *(uint *)(iVar7 + (uVar1 & 0xff) * 4) ^
               puVar4[8] ^ *(uint *)(iVar11 + ((uVar6 & 0xffffff) >> 0x10) * 4) ^
               *(uint *)(iVar12 + ((uVar5 & 0xffff) >> 8) * 4);
    local_34 = *(uint *)(iVar13 + (uVar1 >> 0x18) * 4) ^ *(uint *)(iVar7 + (uVar5 & 0xff) * 4) ^
               puVar4[9] ^ *(uint *)(iVar11 + ((uVar10 & 0xffffff) >> 0x10) * 4) ^
               *(uint *)(iVar12 + ((uVar6 & 0xffff) >> 8) * 4);
    local_40 = *(uint *)(iVar13 + (uVar5 >> 0x18) * 4) ^ *(uint *)(iVar7 + (uVar6 & 0xff) * 4) ^
               puVar4[10] ^ *(uint *)(iVar11 + ((uVar1 & 0xffffff) >> 0x10) * 4) ^
               *(uint *)(iVar12 + ((uVar10 & 0xffff) >> 8) * 4);
    uVar6 = *(uint *)(iVar13 + (uVar6 >> 0x18) * 4) ^ *(uint *)(iVar7 + (uVar10 & 0xff) * 4) ^
            puVar4[0xb] ^ *(uint *)(iVar11 + ((uVar5 & 0xffffff) >> 0x10) * 4) ^
            *(uint *)(iVar12 + ((uVar1 & 0xffff) >> 8) * 4);
    puVar4 = puVar4 + 8;
  }
  iVar7 = DAT_000129c0 + 0x12882;
  uVar2 = param_3[iVar8 * 8];
  uVar14 = *(uint *)(iVar7 + (uVar10 >> 0x18) * 4) & 0xff000000 ^
           (uint)*(byte *)(iVar7 + (uVar1 & 0xff) * 4) ^ uVar2;
  uVar3 = *(undefined4 *)(iVar7 + ((uVar6 & 0xffffff) >> 0x10) * 4);
  uVar9 = *(undefined4 *)(iVar7 + ((uVar5 & 0xffff) >> 8) * 4);
  *param_2 = (char)(uVar14 >> 0x18);
  param_2[1] = (byte)(uVar2 >> 0x10) ^ (byte)((uint)uVar3 >> 0x10);
  param_2[3] = (char)uVar14;
  param_2[2] = (byte)(uVar2 >> 8) ^ (byte)((uint)uVar9 >> 8);
  uVar2 = param_3[iVar8 * 8 + 1];
  uVar14 = *(uint *)(iVar7 + (uVar1 >> 0x18) * 4) & 0xff000000 ^
           (uint)*(byte *)(iVar7 + (uVar5 & 0xff) * 4) ^ uVar2;
  uVar3 = *(undefined4 *)(iVar7 + ((uVar10 & 0xffffff) >> 0x10) * 4);
  uVar9 = *(undefined4 *)(iVar7 + ((uVar6 & 0xffff) >> 8) * 4);
  param_2[4] = (char)(uVar14 >> 0x18);
  param_2[5] = (byte)(uVar2 >> 0x10) ^ (byte)((uint)uVar3 >> 0x10);
  param_2[7] = (char)uVar14;
  param_2[6] = (byte)(uVar2 >> 8) ^ (byte)((uint)uVar9 >> 8);
  uVar2 = param_3[iVar8 * 8 + 2];
  uVar14 = *(uint *)(iVar7 + (uVar5 >> 0x18) * 4) & 0xff000000 ^
           (uint)*(byte *)(iVar7 + (uVar6 & 0xff) * 4) ^ uVar2;
  uVar3 = *(undefined4 *)(iVar7 + ((uVar1 & 0xffffff) >> 0x10) * 4);
  uVar9 = *(undefined4 *)(iVar7 + ((uVar10 & 0xffff) >> 8) * 4);
  param_2[8] = (char)(uVar14 >> 0x18);
  param_2[9] = (byte)(uVar2 >> 0x10) ^ (byte)((uint)uVar3 >> 0x10);
  param_2[0xb] = (char)uVar14;
  uVar6 = *(uint *)(iVar7 + (uVar6 >> 0x18) * 4);
  param_2[10] = (byte)(uVar2 >> 8) ^ (byte)((uint)uVar9 >> 8);
  uVar2 = param_3[iVar8 * 8 + 3];
  uVar6 = uVar6 & 0xff000000 ^ (uint)*(byte *)(iVar7 + (uVar10 & 0xff) * 4) ^ uVar2;
  uVar3 = *(undefined4 *)(iVar7 + ((uVar5 & 0xffffff) >> 0x10) * 4);
  uVar9 = *(undefined4 *)(iVar7 + ((uVar1 & 0xffff) >> 8) * 4);
  param_2[0xc] = (char)(uVar6 >> 0x18);
  param_2[0xd] = (byte)((uint)uVar3 >> 0x10) ^ (byte)(uVar2 >> 0x10);
  param_2[0xe] = (byte)(uVar2 >> 8) ^ (byte)((uint)uVar9 >> 8);
  param_2[0xf] = (char)uVar6;
  return;
}


// ==== FUN_000129c4 @ 000129c4 (size~456) ====

void FUN_000129c4(undefined4 *param_1,int param_2,uint param_3,undefined4 param_4,
                 undefined4 *param_5,int param_6)

{
  byte *pbVar1;
  undefined4 uVar2;
  undefined4 *puVar4;
  undefined4 *puVar3;
  byte *pbVar5;
  undefined4 uVar6;
  undefined4 *puVar7;
  int *piVar8;
  int iVar9;
  uint uVar10;
  undefined4 *puVar11;
  int iVar12;
  byte local_3c [4];
  undefined4 auStack_38 [3];
  int local_2c [2];
  
  piVar8 = *(int **)(DAT_00012b8c + 0x129d4 + DAT_00012b90);
  local_2c[0] = *piVar8;
  if (param_6 == 0) {
    puVar11 = param_1;
    for (uVar10 = param_3; iVar12 = (param_2 + param_3) - uVar10, 0xf < uVar10;
        uVar10 = uVar10 - 0x10) {
      pbVar1 = local_3c;
      puVar3 = puVar11;
      do {
        uVar6 = puVar3[1];
        uVar2 = *puVar3;
        puVar3 = puVar3 + 2;
        *(undefined4 *)pbVar1 = uVar2;
        *(undefined4 *)(pbVar1 + 4) = uVar6;
        pbVar1 = pbVar1 + 8;
      } while (puVar3 != puVar11 + 4);
      FUN_00012638(puVar11,iVar12,param_4);
      iVar9 = 0;
      do {
        *(byte *)(iVar12 + iVar9) = *(byte *)((int)param_5 + iVar9) ^ *(byte *)(iVar12 + iVar9);
        iVar9 = iVar9 + 1;
      } while (iVar9 != 0x10);
      pbVar1 = local_3c;
      puVar3 = param_5;
      do {
        uVar2 = *(undefined4 *)pbVar1;
        uVar6 = *(undefined4 *)(pbVar1 + 4);
        pbVar1 = pbVar1 + 8;
        *puVar3 = uVar2;
        puVar3[1] = uVar6;
        puVar3 = puVar3 + 2;
      } while (pbVar1 != (byte *)(auStack_38 + 3));
      puVar11 = puVar11 + 4;
    }
    param_1 = (undefined4 *)((int)param_1 + (param_3 & 0xfffffff0));
    if ((param_3 & 0xf) != 0) {
      pbVar1 = local_3c;
      puVar11 = param_1 + 4;
      pbVar5 = pbVar1;
      do {
        uVar2 = *param_1;
        uVar6 = param_1[1];
        param_1 = param_1 + 2;
        *(undefined4 *)pbVar5 = uVar2;
        *(undefined4 *)(pbVar5 + 4) = uVar6;
        pbVar5 = pbVar5 + 8;
      } while (param_1 != puVar11);
      FUN_00012638(pbVar1,pbVar1,param_4);
      uVar10 = 0;
      do {
        *(byte *)(param_2 + (param_3 & 0xfffffff0) + uVar10) =
             *(byte *)((int)param_5 + uVar10) ^ pbVar1[uVar10];
        uVar10 = uVar10 + 1;
      } while (uVar10 != (param_3 & 0xf));
      do {
        uVar2 = *(undefined4 *)pbVar1;
        uVar6 = *(undefined4 *)(pbVar1 + 4);
        pbVar1 = pbVar1 + 8;
        *param_5 = uVar2;
        param_5[1] = uVar6;
        param_5 = param_5 + 2;
      } while (pbVar1 != (byte *)(auStack_38 + 3));
    }
  }
  else {
    uVar10 = param_3;
    while( true ) {
      puVar11 = (undefined4 *)((param_2 + param_3) - uVar10);
      if (uVar10 < 0x10) break;
      iVar12 = 0;
      do {
        local_3c[iVar12] =
             *(byte *)((int)param_5 + iVar12) ^
             *(byte *)((int)param_1 + iVar12 + (param_3 - uVar10));
        iVar12 = iVar12 + 1;
      } while (iVar12 != 0x10);
      FUN_000122b4(local_3c,puVar11,param_4);
      puVar3 = puVar11;
      puVar7 = param_5;
      do {
        puVar4 = puVar3 + 1;
        *puVar7 = *puVar3;
        puVar3 = puVar4;
        puVar7 = puVar7 + 1;
      } while (puVar4 != puVar11 + 4);
      uVar10 = uVar10 - 0x10;
    }
    puVar11 = (undefined4 *)(param_2 + (param_3 & 0xfffffff0));
    if ((param_3 & 0xf) != 0) {
      uVar10 = 0;
      pbVar1 = local_3c;
      do {
        pbVar1[uVar10] =
             *(byte *)((int)param_5 + uVar10) ^
             *(byte *)((int)param_1 + uVar10 + (param_3 & 0xfffffff0));
        uVar10 = uVar10 + 1;
      } while (uVar10 != (param_3 & 0xf));
      do {
        pbVar1[uVar10] = *(byte *)((int)param_5 + uVar10);
        uVar10 = uVar10 + 1;
      } while (uVar10 < 0x10);
      FUN_000122b4(pbVar1,pbVar1,param_4);
      pbVar5 = pbVar1;
      do {
        uVar2 = *(undefined4 *)pbVar5;
        uVar6 = *(undefined4 *)(pbVar5 + 4);
        pbVar5 = pbVar5 + 8;
        *puVar11 = uVar2;
        puVar11[1] = uVar6;
        puVar11 = puVar11 + 2;
      } while (pbVar5 != (byte *)(auStack_38 + 3));
      do {
        uVar2 = *(undefined4 *)pbVar1;
        uVar6 = *(undefined4 *)(pbVar1 + 4);
        pbVar1 = pbVar1 + 8;
        *param_5 = uVar2;
        param_5[1] = uVar6;
        param_5 = param_5 + 2;
      } while (pbVar1 != (byte *)(auStack_38 + 3));
    }
  }
  if (local_2c[0] != *piVar8) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail();
  }
  return;
}


// ==== FUN_00012b94 @ 00012b94 (size~156) ====

void FUN_00012b94(int param_1,byte *param_2,int param_3,undefined4 param_4,int param_5,int param_6,
                 uint *param_7)

{
  uint *puVar1;
  uint uVar2;
  uint uVar3;
  byte *pbVar4;
  byte *pbVar5;
  undefined4 uVar6;
  
  uVar2 = *param_7;
  pbVar4 = (byte *)(param_1 + -1);
  pbVar5 = param_2 + param_3;
  puVar1 = param_7;
  uVar6 = param_4;
  for (; param_2 != pbVar5; param_2 = param_2 + 1) {
    if (uVar2 == 0) {
      FUN_000122b4(param_5,param_6,param_4,puVar1,uVar6);
      uVar3 = (((uint)*(byte *)(param_5 + 0xd) << 0x10 | (uint)*(byte *)(param_5 + 0xc) << 0x18) ^
               (uint)*(byte *)(param_5 + 0xf) | (uint)*(byte *)(param_5 + 0xe) << 8) + 1;
      puVar1 = (uint *)(uVar3 >> 0x10);
      *(char *)(param_5 + 0xc) = (char)(uVar3 >> 0x18);
      *(char *)(param_5 + 0xd) = (char)(uVar3 >> 0x10);
      *(char *)(param_5 + 0xe) = (char)(uVar3 >> 8);
      *(char *)(param_5 + 0xf) = (char)uVar3;
      if (uVar3 == 0) {
        uVar3 = (((uint)*(byte *)(param_5 + 9) << 0x10 | (uint)*(byte *)(param_5 + 8) << 0x18) ^
                 (uint)*(byte *)(param_5 + 0xb) | (uint)*(byte *)(param_5 + 10) << 8) + 1;
        puVar1 = (uint *)(uVar3 >> 0x10);
        *(char *)(param_5 + 8) = (char)(uVar3 >> 0x18);
        *(char *)(param_5 + 9) = (char)(uVar3 >> 0x10);
        *(char *)(param_5 + 10) = (char)(uVar3 >> 8);
        *(char *)(param_5 + 0xb) = (char)uVar3;
      }
    }
    pbVar4 = pbVar4 + 1;
    *param_2 = *(byte *)(param_6 + uVar2) ^ *pbVar4;
    uVar2 = uVar2 + 1 & 0xf;
  }
  *param_7 = uVar2;
  return;
}


// ==== FUN_00012c30 @ 00012c30 (size~50) ====

int * FUN_00012c30(int param_1)

{
  int iVar1;
  int *piVar2;
  
  iVar1 = *(int *)(FUN_00012c30 + DAT_00012c64 + 6);
  piVar2 = (int *)(iVar1 + 0x10);
  while( true ) {
    if ((int *)(iVar1 + *(int *)(iVar1 + 0xc) + 0x10) <= piVar2) {
      return (int *)0x0;
    }
    if (*piVar2 == param_1) break;
    piVar2 = (int *)((int)piVar2 + (piVar2[3] + 3U & 0xfffffffc) + 0x10);
  }
  return piVar2;
}


// ==== FUN_00012c68 @ 00012c68 (size~26) ====

uint FUN_00012c68(int param_1,undefined4 param_2,undefined4 param_3,undefined4 param_4)

{
  uint uVar1;
  
  uVar1 = FUN_00012e50(0xffffffff,param_1 + 8,*(int *)(param_1 + 0xc) + 8,param_4,param_4);
  return ~uVar1;
}


// ==== FUN_00012c76 @ 00012c76 (size~24) ====

uint FUN_00012c76(byte *param_1)

{
  return (uint)param_1[2] << 0x10 | (uint)param_1[1] << 8 | (uint)*param_1 |
         (uint)param_1[3] << 0x18;
}


// ==== FUN_00012cd4 @ 00012cd4 (size~34) ====

undefined4 FUN_00012cd4(undefined4 *param_1)

{
  undefined4 *puVar2;
  undefined4 *puVar1;
  undefined4 *puVar3;
  
  if (param_1 != (undefined4 *)0x0) {
    puVar1 = param_1;
    puVar3 = (undefined4 *)(DAT_00012cf8 + 0x12ce0);
    do {
      puVar2 = puVar1 + 1;
      *puVar3 = *puVar1;
      puVar1 = puVar2;
      puVar3 = puVar3 + 1;
    } while (puVar2 != param_1 + 4);
    *(undefined1 *)(DAT_00012cfc + 0x12cf2) = 1;
  }
  return 0;
}


// ==== FUN_00012d00 @ 00012d00 (size~150) ====

undefined4
FUN_00012d00(undefined4 param_1,void *param_2,uint param_3,undefined4 *param_4,undefined4 *param_5)

{
  undefined4 *puVar1;
  undefined4 uVar2;
  int iVar3;
  undefined4 local_30;
  undefined4 local_2c;
  undefined4 local_28;
  undefined4 local_24;
  
  iVar3 = *(int *)(DAT_00012d98 + 0x12d0e);
  puVar1 = (undefined4 *)FUN_00012c30();
  if (puVar1 == (undefined4 *)0x0) {
    return 0xffffffff;
  }
  if (param_3 < (uint)puVar1[3]) {
LAB_00012d88:
    uVar2 = 0xfffffffe;
  }
  else {
    if ((int)(puVar1[2] << 0x1f) < 0) {
      if (*(char *)(DAT_00012d9c + 0x12d32) == '\0') goto LAB_00012d88;
      local_30 = *(undefined4 *)(iVar3 + 8);
      local_2c = *puVar1;
      local_28 = puVar1[1];
      local_24 = 0;
      FUN_00012efc(param_2,puVar1[3],puVar1 + 4,puVar1[3],DAT_00012da0 + 0x12d50,0x80,&local_30,0x10
                  );
    }
    else {
      memcpy(param_2,puVar1 + 4,puVar1[3]);
    }
    if (param_4 != (undefined4 *)0x0) {
      *param_4 = puVar1[3];
    }
    if (param_5 == (undefined4 *)0x0) {
      uVar2 = 0;
    }
    else {
      *param_5 = puVar1[2];
      uVar2 = 0;
    }
  }
  return uVar2;
}


// ==== FUN_00012da4 @ 00012da4 (size~200) ====

undefined4 FUN_00012da4(void *param_1,uint param_2,undefined4 param_3,undefined4 param_4)

{
  undefined4 uVar1;
  int iVar2;
  void *__addr;
  int *piVar3;
  uint __len;
  int iVar4;
  
  iVar4 = DAT_00012e38 + 0x12db4;
  if (0x1000 < param_2) {
    return 0xffffffff;
  }
  __len = param_2;
  if (param_2 == 0) {
    __len = 0x1000;
  }
  iVar2 = open((char *)(DAT_00012e3c + 0x12dc8),DAT_00012e34,param_3,param_4,param_1,param_2,param_3
              );
  __addr = mmap((void *)0x0,__len,1,1,iVar2,(__off_t)param_1);
  if (__addr == (void *)0xffffffff) {
    fprintf((FILE *)(*(int *)(iVar4 + DAT_00012e40) + 0xa8),(char *)(DAT_00012e44 + 0x12df0),iVar2,
            param_1);
  }
  else {
    __memcpy_chk(DAT_00012e48 + 0x12e02,__addr,__len,0x1000);
    munmap(__addr,__len);
  }
  close(iVar2);
  iVar4 = DAT_00012e4c;
  piVar3 = (int *)(DAT_00012e4c + 0x12e20);
  if ((piVar3 == (int *)0x0) || (__len == 0)) {
    return 0xffffffff;
  }
  *(int **)(DAT_00012ccc + 0x12c9c) = piVar3;
  *(uint *)(DAT_00012cd0 + 0x12ca2) = __len;
  if (*piVar3 != DAT_00012cc8) {
    return 0xfffffffe;
  }
  iVar2 = *(int *)(iVar4 + 0x12e24);
  iVar4 = FUN_00012c68();
  if (iVar2 == iVar4) {
    uVar1 = 0;
  }
  else {
    uVar1 = 0xfffffffe;
  }
  return uVar1;
}


// ==== FUN_00012e50 @ 00012e50 (size~148) ====

void FUN_00012e50(undefined4 param_1,uint param_2,uint param_3)

{
  int iVar1;
  uint uVar2;
  int iVar3;
  
  uVar2 = param_3;
  if ((param_2 & 3) != 0) {
    while (uVar2 != 0) {
      param_2 = param_2 + 1;
      param_3 = param_3 - 1;
      if (param_3 == 0) break;
      uVar2 = param_2 & 3;
    }
  }
  for (uVar2 = 0; uVar2 != param_3 >> 2; uVar2 = uVar2 + 1) {
  }
  iVar1 = uVar2 * 4 + (param_2 - 4);
  if ((param_3 & 3) != 0) {
    iVar3 = iVar1 + (param_3 & 3);
    do {
      iVar1 = iVar1 + 1;
    } while (iVar1 != iVar3);
  }
  return;
}


// ==== FUN_00012efc @ 00012efc (size~182) ====

void FUN_00012efc(undefined4 param_1,uint param_2,undefined4 param_3,uint param_4,undefined4 param_5
                 ,undefined4 param_6,int param_7,uint param_8)

{
  int iVar1;
  int *piVar2;
  undefined4 local_144;
  undefined1 auStack_140 [244];
  undefined1 auStack_4c [16];
  undefined1 auStack_3c [16];
  int local_2c;
  
  piVar2 = *(int **)(DAT_00012fb4 + 0x12f0c + DAT_00012fb8);
  local_2c = *piVar2;
  if (param_2 < param_4) {
    printf((char *)(DAT_00012fbc + 0x12f32),(char *)(DAT_00012fc0 + 0x12f2c),0x10,param_2,param_4);
  }
  else {
    memset(auStack_4c,0,0x10);
    memset(auStack_3c,0,0x10);
    local_144 = 0;
    if ((param_7 != 0) && (param_8 != 0)) {
      if (0xf < param_8) {
        param_8 = 0x10;
      }
      __memcpy_chk(auStack_4c,param_7,param_8,0x10);
    }
    iVar1 = FUN_00011e38(param_5,param_6,auStack_140);
    if (-1 < iVar1) {
      FUN_00012b94(param_3,param_1,param_4,auStack_140,auStack_4c,auStack_3c,&local_144);
      goto LAB_00012f9c;
    }
    printf((char *)(DAT_00012fc4 + 0x12f7e),(char *)(DAT_00012fc8 + 0x12f80),0x1b);
  }
  param_4 = 0;
LAB_00012f9c:
  if (local_2c != *piVar2) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(param_4);
  }
  return;
}


// ==== FUN_00012fcc @ 00012fcc (size~98) ====

void FUN_00012fcc(undefined4 *param_1,uint param_2,undefined4 param_3,undefined4 param_4,int param_5
                 )

{
  undefined4 uVar1;
  undefined4 *puVar2;
  undefined4 *puVar4;
  undefined4 *puVar3;
  int *piVar5;
  undefined1 auStack_88 [116];
  int local_14;
  
  piVar5 = *(int **)(DAT_00013030 + 0x12fd8 + DAT_00013034);
  local_14 = *piVar5;
  if ((param_5 == 3) && (0x1f < param_2)) {
    puVar2 = (undefined4 *)FUN_00011a80(param_3,param_4,0,auStack_88);
    puVar3 = puVar2;
    do {
      puVar4 = puVar3 + 1;
      *param_1 = *puVar3;
      param_1 = param_1 + 1;
      puVar3 = puVar4;
    } while (puVar4 != puVar2 + 8);
    uVar1 = 0x20;
  }
  else {
    printf((char *)(DAT_00013038 + 0x12ff2),(char *)(DAT_0001303c + 0x12ff4),0x8b,param_5);
    uVar1 = 0;
  }
  if (local_14 != *piVar5) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(uVar1);
  }
  return;
}


// ==== FUN_00013040 @ 00013040 (size~112) ====

void FUN_00013040(undefined1 *param_1,undefined1 *param_2)

{
  undefined1 uVar1;
  undefined1 uVar2;
  undefined1 uVar3;
  undefined1 uVar4;
  undefined1 uVar5;
  undefined1 uVar6;
  undefined1 uVar7;
  undefined1 uVar8;
  undefined1 uVar9;
  undefined1 uVar10;
  undefined1 uVar11;
  undefined1 uVar12;
  undefined1 uVar13;
  undefined1 uVar14;
  undefined1 uVar15;
  
  uVar1 = param_1[8];
  uVar2 = param_1[0xd];
  uVar3 = param_1[2];
  uVar4 = param_1[7];
  uVar11 = *param_1;
  uVar12 = param_1[5];
  uVar13 = param_1[10];
  uVar14 = param_1[0xf];
  uVar15 = param_1[4];
  uVar5 = param_1[9];
  uVar6 = param_1[0xe];
  uVar7 = param_1[1];
  uVar8 = param_1[0xc];
  uVar9 = param_1[6];
  uVar10 = param_1[0xb];
  param_2[7] = param_1[3];
  *param_2 = uVar11;
  param_2[8] = uVar1;
  param_2[1] = uVar12;
  param_2[9] = uVar2;
  param_2[2] = uVar13;
  param_2[3] = uVar14;
  param_2[4] = uVar15;
  param_2[5] = uVar5;
  param_2[6] = uVar6;
  param_2[10] = uVar3;
  param_2[0xc] = uVar8;
  param_2[0xb] = uVar4;
  param_2[0xd] = uVar7;
  param_2[0xe] = uVar9;
  param_2[0xf] = uVar10;
  return;
}


// ==== FUN_000130b0 @ 000130b0 (size~494) ====

void FUN_000130b0(byte *param_1,byte *param_2)

{
  byte bVar1;
  byte bVar2;
  byte bVar3;
  byte bVar4;
  byte bVar5;
  byte bVar6;
  byte bVar7;
  byte bVar8;
  byte bVar9;
  byte bVar10;
  byte bVar11;
  byte bVar12;
  byte bVar13;
  byte bVar14;
  byte bVar15;
  byte bVar16;
  byte bVar17;
  byte bVar18;
  byte bVar19;
  byte bVar20;
  byte bVar21;
  byte bVar22;
  byte bVar23;
  byte bVar24;
  byte bVar25;
  byte bVar26;
  byte bVar27;
  byte bVar28;
  byte bVar29;
  byte bVar30;
  byte bVar31;
  byte bVar32;
  byte bVar33;
  byte bVar34;
  byte bVar35;
  byte bVar36;
  byte bVar37;
  byte bVar38;
  byte bVar39;
  byte bVar40;
  byte bVar41;
  byte bVar42;
  byte bVar43;
  byte bVar44;
  byte bVar45;
  byte bVar46;
  int iVar47;
  int iVar48;
  
  bVar1 = param_1[0xf];
  bVar2 = *param_1;
  bVar17 = param_1[5];
  iVar47 = DAT_000132a0 + 0x130c4;
  bVar3 = param_1[10];
  iVar48 = DAT_000132a4 + 0x130d4;
  bVar23 = *(byte *)(iVar47 + (uint)bVar3);
  bVar24 = *(byte *)(iVar48 + (uint)bVar1);
  bVar25 = *(byte *)(iVar47 + (uint)bVar1);
  bVar26 = *(byte *)(iVar48 + (uint)bVar2);
  bVar4 = param_1[4];
  bVar18 = param_1[0xe];
  bVar5 = param_1[3];
  bVar19 = param_1[9];
  bVar27 = *(byte *)(iVar47 + (uint)bVar4);
  bVar28 = *(byte *)(iVar48 + (uint)bVar19);
  bVar29 = *(byte *)(iVar47 + (uint)bVar19);
  bVar30 = *(byte *)(iVar48 + (uint)bVar18);
  bVar31 = *(byte *)(iVar47 + (uint)bVar18);
  bVar32 = *(byte *)(iVar48 + (uint)bVar5);
  bVar11 = *(byte *)(iVar47 + (uint)bVar5);
  bVar12 = *(byte *)(iVar48 + (uint)bVar4);
  bVar6 = param_1[8];
  bVar7 = param_1[7];
  bVar20 = param_1[2];
  bVar21 = param_1[0xd];
  bVar33 = *(byte *)(iVar47 + (uint)bVar6);
  bVar34 = *(byte *)(iVar48 + (uint)bVar21);
  bVar35 = *(byte *)(iVar47 + (uint)bVar21);
  bVar36 = *(byte *)(iVar48 + (uint)bVar20);
  bVar37 = *(byte *)(iVar47 + (uint)bVar20);
  bVar38 = *(byte *)(iVar48 + (uint)bVar7);
  bVar13 = *(byte *)(iVar47 + (uint)bVar7);
  bVar14 = *(byte *)(iVar48 + (uint)bVar6);
  bVar8 = param_1[0xc];
  bVar22 = param_1[6];
  bVar9 = param_1[1];
  bVar10 = param_1[0xb];
  bVar39 = *(byte *)(iVar47 + (uint)bVar8);
  bVar40 = *(byte *)(iVar48 + (uint)bVar9);
  bVar41 = *(byte *)(iVar47 + (uint)bVar9);
  bVar42 = *(byte *)(iVar48 + (uint)bVar22);
  bVar43 = *(byte *)(iVar47 + (uint)bVar22);
  bVar44 = *(byte *)(iVar47 + (uint)bVar2);
  bVar45 = *(byte *)(iVar48 + (uint)bVar10);
  bVar15 = *(byte *)(iVar47 + (uint)bVar10);
  bVar46 = *(byte *)(iVar48 + (uint)bVar17);
  bVar16 = *(byte *)(iVar48 + (uint)bVar8);
  param_2[1] = bVar1 ^ bVar2 ^ *(byte *)(iVar47 + (uint)bVar17) ^ *(byte *)(iVar48 + (uint)bVar3);
  *param_2 = bVar3 ^ bVar1 ^ bVar44 ^ bVar46;
  param_2[2] = bVar17 ^ bVar2 ^ bVar23 ^ bVar24;
  param_2[3] = bVar3 ^ bVar17 ^ bVar25 ^ bVar26;
  param_2[7] = bVar18 ^ bVar19 ^ bVar11 ^ bVar12;
  param_2[4] = bVar5 ^ bVar18 ^ bVar27 ^ bVar28;
  param_2[5] = bVar5 ^ bVar4 ^ bVar29 ^ bVar30;
  param_2[6] = bVar19 ^ bVar4 ^ bVar31 ^ bVar32;
  param_2[0xb] = bVar20 ^ bVar21 ^ bVar13 ^ bVar14;
  param_2[8] = bVar7 ^ bVar20 ^ bVar33 ^ bVar34;
  param_2[9] = bVar7 ^ bVar6 ^ bVar35 ^ bVar36;
  param_2[10] = bVar21 ^ bVar6 ^ bVar37 ^ bVar38;
  param_2[0xc] = bVar10 ^ bVar22 ^ bVar39 ^ bVar40;
  param_2[0xd] = bVar10 ^ bVar8 ^ bVar41 ^ bVar42;
  param_2[0xe] = bVar9 ^ bVar8 ^ bVar43 ^ bVar45;
  param_2[0xf] = bVar22 ^ bVar9 ^ bVar15 ^ bVar16;
  return;
}


// ==== FUN_00014f18 @ 00014f18 (size~3786) ====

void FUN_00014f18(void)

{
  int *piVar1;
  
  piVar1 = *(int **)(DAT_000132d4 + 0x132b8 + DAT_000132d8);
  if (DAT_000132d0 + 0xd4fU < 0x269) {
                    /* WARNING: Could not recover jumptable at 0x00013302. Too many branches */
                    /* WARNING: Treating indirect jump as call */
    (*(code *)((int)&switchD_00013302::switchdataD_00013304 +
              (&switchD_00013302::switchdataD_00013304)[DAT_000132d0 + 0xd4fU]))();
    return;
  }
  if (*piVar1 != *piVar1) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail();
  }
  return;
}


// ==== FUN_00014f24 @ 00014f24 (size~228) ====

void FUN_00014f24(undefined4 param_1)

{
  char cVar1;
  FILE *__stream;
  char *pcVar2;
  size_t sVar3;
  int iVar4;
  undefined4 uVar5;
  size_t *psVar6;
  uint uVar7;
  int *piVar8;
  char acStack_41c [1024];
  int local_1c;
  
  piVar8 = *(int **)(DAT_00015008 + 0x14f30 + DAT_0001500c);
  psVar6 = (size_t *)(DAT_00015010 + 0x14f36);
  local_1c = *piVar8;
  if (*psVar6 == 0) {
    memset(acStack_41c,0,0x400);
    __stream = fopen((char *)(DAT_00015014 + 0x14f58),(char *)(DAT_00015018 + 0x14f5a));
    fread(acStack_41c,1,0x3ff,__stream);
    fclose(__stream);
    pcVar2 = strstr(acStack_41c,(char *)(DAT_0001501c + 0x14f7a));
    pcVar2 = strtok(pcVar2 + 9,(char *)(DAT_00015020 + 0x14f84));
    sVar3 = strlen(pcVar2);
    *psVar6 = sVar3;
    __memcpy_chk(DAT_00015024 + 0x14f98,pcVar2,sVar3,0x40);
  }
  uVar7 = *(uint *)(DAT_00015028 + 0x14fa2);
  if (uVar7 < 0x21) {
    __memcpy_chk(acStack_41c,DAT_0001502c + 0x14fae,uVar7,0x20);
    cVar1 = (char)uVar7;
    for (; uVar7 != 0x20; uVar7 = uVar7 + 1) {
      acStack_41c[uVar7] = ' ' - cVar1;
    }
  }
  else {
    iVar4 = FUN_00012fcc(acStack_41c,0x20,DAT_00015030 + 0x14fd4,uVar7,3);
    if (iVar4 == 0) {
      puts((char *)(DAT_00015034 + 0x14fe0));
      uVar5 = 0xffffffff;
      goto LAB_00014ff2;
    }
  }
  FUN_00014f18(acStack_41c,param_1);
  uVar5 = 0;
LAB_00014ff2:
  if (local_1c != *piVar8) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(uVar5);
  }
  return;
}


// ==== __libc_init @ 00027000 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __libc_init(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== __cxa_atexit @ 00027004 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __cxa_atexit(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== getopt_long @ 00027008 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void getopt_long(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== printf @ 0002700c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int printf(char *__format,...)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== fprintf @ 00027010 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int fprintf(FILE *__stream,char *__format,...)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== exit @ 00027014 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void exit(int __status)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== fputs @ 00027018 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int fputs(char *__s,FILE *__stream)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== __aeabi_unwind_cpp_pr0 @ 00027028 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __aeabi_unwind_cpp_pr0(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== fopen @ 0002702c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

FILE * fopen(char *__filename,char *__modes)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== fseek @ 00027030 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int fseek(FILE *__stream,long __off,int __whence)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== ftell @ 00027034 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

long ftell(FILE *__stream)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== fclose @ 00027038 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int fclose(FILE *__stream)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== fwrite @ 0002703c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

size_t fwrite(void *__ptr,size_t __size,size_t __n,FILE *__s)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== fread @ 00027040 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

size_t fread(void *__ptr,size_t __size,size_t __n,FILE *__stream)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== puts @ 00027044 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int puts(char *__s)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== malloc @ 00027048 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void * malloc(size_t __size)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== time @ 0002704c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

time_t time(time_t *__timer)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== localtime @ 00027050 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

tm * localtime(time_t *__timer)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== __sprintf_chk @ 00027054 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __sprintf_chk(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== sscanf @ 00027058 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int sscanf(char *__s,char *__format,...)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== __stack_chk_fail @ 0002705c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __stack_chk_fail(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== strtoll @ 00027064 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

longlong strtoll(char *__nptr,char **__endptr,int __base)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== __aeabi_unwind_cpp_pr1 @ 00027068 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __aeabi_unwind_cpp_pr1(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== sprintf @ 0002706c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int sprintf(char *__s,char *__format,...)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== putchar @ 00027070 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int putchar(int __c)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== strlen @ 00027074 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

size_t strlen(char *__s)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== strcmp @ 00027078 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int strcmp(char *__s1,char *__s2)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== memset @ 0002707c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void * memset(void *__s,int __c,size_t __n)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== strncpy @ 00027080 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

char * strncpy(char *__dest,char *__src,size_t __n)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== memcpy @ 00027084 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void * memcpy(void *__dest,void *__src,size_t __n)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== memcmp @ 00027088 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int memcmp(void *__s1,void *__s2,size_t __n)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== free @ 0002708c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void free(void *__ptr)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== system @ 00027090 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int system(char *__command)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== __memcpy_chk @ 00027094 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __memcpy_chk(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== __aeabi_llsr @ 00027098 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __aeabi_llsr(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== open @ 0002709c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int open(char *__file,int __oflag,...)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== mmap @ 000270a0 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void * mmap(void *__addr,size_t __len,int __prot,int __flags,int __fd,__off_t __offset)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== munmap @ 000270a4 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int munmap(void *__addr,size_t __len)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== close @ 000270a8 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int close(int __fd)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== strstr @ 000270ac (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

char * strstr(char *__haystack,char *__needle)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== strtok @ 000270b0 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

char * strtok(char *__s,char *__delim)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


