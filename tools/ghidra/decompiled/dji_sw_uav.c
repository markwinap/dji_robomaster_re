// ==== __libc_init @ 00010b40 (size~12) ====

void __libc_init(void)

{
  (*(code *)PTR___libc_init_00013f58)();
  return;
}


// ==== __cxa_atexit @ 00010b4c (size~12) ====

void __cxa_atexit(void)

{
  (*(code *)PTR___cxa_atexit_00013f5c)();
  return;
}


// ==== SW_Wait_Queue_Delete @ 00010b58 (size~12) ====

void SW_Wait_Queue_Delete(void)

{
  (*(code *)PTR_SW_Wait_Queue_Delete_00013f60)();
  return;
}


// ==== SW_Alg_Del_Packet_Array @ 00010b64 (size~12) ====

void SW_Alg_Del_Packet_Array(void)

{
  (*(code *)PTR_SW_Alg_Del_Packet_Array_00013f64)();
  return;
}


// ==== free @ 00010b70 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void free(void *__ptr)

{
  (*(code *)PTR_free_00013f68)(__ptr);
  return;
}


// ==== duss_log_gen_head @ 00010b7c (size~12) ====

void duss_log_gen_head(void)

{
  (*(code *)PTR_duss_log_gen_head_00013f6c)();
  return;
}


// ==== duss_log_print @ 00010b88 (size~12) ====

void duss_log_print(void)

{
  (*(code *)PTR_duss_log_print_00013f70)();
  return;
}


// ==== SW_Uav_Dsock_Handle_Create @ 00010b94 (size~12) ====

void SW_Uav_Dsock_Handle_Create(void)

{
  (*(code *)PTR_SW_Uav_Dsock_Handle_Create_00013f74)();
  return;
}


// ==== malloc @ 00010ba0 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void * malloc(size_t __size)

{
  void *pvVar1;
  
  pvVar1 = (void *)(*(code *)PTR_malloc_00013f78)(__size);
  return pvVar1;
}


// ==== SW_Pro_Uav_Pro_Recv @ 00010bac (size~12) ====

void SW_Pro_Uav_Pro_Recv(void)

{
  (*(code *)PTR_SW_Pro_Uav_Pro_Recv_00013f7c)();
  return;
}


// ==== usleep @ 00010bb8 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int usleep(__useconds_t __useconds)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_usleep_00013f80)(__useconds);
  return iVar1;
}


// ==== SW_Uav_Dsock_Send @ 00010bc4 (size~12) ====

void SW_Uav_Dsock_Send(void)

{
  (*(code *)PTR_SW_Uav_Dsock_Send_00013f84)();
  return;
}


// ==== SW_Uav_Dsock_Handle_Del @ 00010bd0 (size~12) ====

void SW_Uav_Dsock_Handle_Del(void)

{
  (*(code *)PTR_SW_Uav_Dsock_Handle_Del_00013f88)();
  return;
}


// ==== printf @ 00010bdc (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int printf(char *__format,...)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_printf_00013f8c)(__format);
  return iVar1;
}


// ==== __stack_chk_fail @ 00010be8 (size~12) ====

void __stack_chk_fail(void)

{
  (*(code *)PTR___stack_chk_fail_00013f90)();
  return;
}


// ==== memset @ 00010bf4 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void * memset(void *__s,int __c,size_t __n)

{
  void *pvVar1;
  
  pvVar1 = (void *)(*(code *)PTR_memset_00013f94)(__s);
  return pvVar1;
}


// ==== duss_event_send @ 00010c00 (size~12) ====

void duss_event_send(void)

{
  (*(code *)PTR_duss_event_send_00013f98)();
  return;
}


// ==== SW_Uav_Dsock_Recv @ 00010c0c (size~12) ====

void SW_Uav_Dsock_Recv(void)

{
  (*(code *)PTR_SW_Uav_Dsock_Recv_00013f9c)();
  return;
}


// ==== SW_Pro_Uav_Osd_Send @ 00010c18 (size~12) ====

void SW_Pro_Uav_Osd_Send(void)

{
  (*(code *)PTR_SW_Pro_Uav_Osd_Send_00013fa0)();
  return;
}


// ==== duss_osal_get_boot_time @ 00010c24 (size~12) ====

void duss_osal_get_boot_time(void)

{
  (*(code *)PTR_duss_osal_get_boot_time_00013fa4)();
  return;
}


// ==== __aeabi_uldivmod @ 00010c30 (size~12) ====

void __aeabi_uldivmod(void)

{
  (*(code *)PTR___aeabi_uldivmod_00013fa8)();
  return;
}


// ==== SW_Pro_Uav_Download_Send @ 00010c3c (size~12) ====

void SW_Pro_Uav_Download_Send(void)

{
  (*(code *)PTR_SW_Pro_Uav_Download_Send_00013fac)();
  return;
}


// ==== SW_Pro_Uav_Stream_Send @ 00010c48 (size~12) ====

void SW_Pro_Uav_Stream_Send(void)

{
  (*(code *)PTR_SW_Pro_Uav_Stream_Send_00013fb0)();
  return;
}


// ==== SW_Wait_Queue_GetData @ 00010c54 (size~12) ====

void SW_Wait_Queue_GetData(void)

{
  (*(code *)PTR_SW_Wait_Queue_GetData_00013fb4)();
  return;
}


// ==== SW_Wait_Queue_PutData @ 00010c60 (size~12) ====

void SW_Wait_Queue_PutData(void)

{
  (*(code *)PTR_SW_Wait_Queue_PutData_00013fb8)();
  return;
}


// ==== SW_Thread_Create @ 00010c6c (size~12) ====

void SW_Thread_Create(void)

{
  (*(code *)PTR_SW_Thread_Create_00013fbc)();
  return;
}


// ==== SW_Thread_Del @ 00010c78 (size~12) ====

void SW_Thread_Del(void)

{
  (*(code *)PTR_SW_Thread_Del_00013fc0)();
  return;
}


// ==== SW_Pro_Uav_Entry_Start @ 00010c84 (size~12) ====

void SW_Pro_Uav_Entry_Start(void)

{
  (*(code *)PTR_SW_Pro_Uav_Entry_Start_00013fc4)();
  return;
}


// ==== SW_Alg_Init_Packet_Array @ 00010c90 (size~12) ====

void SW_Alg_Init_Packet_Array(void)

{
  (*(code *)PTR_SW_Alg_Init_Packet_Array_00013fc8)();
  return;
}


// ==== SW_Alg_Init_Empty_Wait_Queue @ 00010c9c (size~12) ====

void SW_Alg_Init_Empty_Wait_Queue(void)

{
  (*(code *)PTR_SW_Alg_Init_Empty_Wait_Queue_00013fcc)();
  return;
}


// ==== SW_Wait_Queue_Create @ 00010ca8 (size~12) ====

void SW_Wait_Queue_Create(void)

{
  (*(code *)PTR_SW_Wait_Queue_Create_00013fd0)();
  return;
}


// ==== SW_Pro_Uav_Entry_Stop @ 00010cb4 (size~12) ====

void SW_Pro_Uav_Entry_Stop(void)

{
  (*(code *)PTR_SW_Pro_Uav_Entry_Stop_00013fd4)();
  return;
}


// ==== duss_sketch_initialize @ 00010cc0 (size~12) ====

void duss_sketch_initialize(void)

{
  (*(code *)PTR_duss_sketch_initialize_00013fd8)();
  return;
}


// ==== fputs @ 00010ccc (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int fputs(char *__s,FILE *__stream)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_fputs_00013fdc)(__s);
  return iVar1;
}


// ==== duss_sketch_get_config_file_name @ 00010cd8 (size~12) ====

void duss_sketch_get_config_file_name(void)

{
  (*(code *)PTR_duss_sketch_get_config_file_name_00013fe0)();
  return;
}


// ==== duss_mb_create_route_table @ 00010ce4 (size~12) ====

void duss_mb_create_route_table(void)

{
  (*(code *)PTR_duss_mb_create_route_table_00013fe4)();
  return;
}


// ==== duss_event_create_client @ 00010cf0 (size~12) ====

void duss_event_create_client(void)

{
  (*(code *)PTR_duss_event_create_client_00013fe8)();
  return;
}


// ==== duss_event_start_client @ 00010cfc (size~12) ====

void duss_event_start_client(void)

{
  (*(code *)PTR_duss_event_start_client_00013fec)();
  return;
}


// ==== exit @ 00010d08 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void exit(int __status)

{
  (*(code *)PTR_exit_00013ff0)(__status);
  return;
}


// ==== SW_Pro_Uav_Entry_Init @ 00010d14 (size~12) ====

void SW_Pro_Uav_Entry_Init(void)

{
  (*(code *)PTR_SW_Pro_Uav_Entry_Init_00013ff4)();
  return;
}


// ==== SW_Pro_Uav_Stream_Get_Pkt_Status @ 00010d20 (size~12) ====

void SW_Pro_Uav_Stream_Get_Pkt_Status(void)

{
  (*(code *)PTR_SW_Pro_Uav_Stream_Get_Pkt_Status_00013ff8)();
  return;
}


// ==== SW_Wait_Queue_Num @ 00010d2c (size~12) ====

void SW_Wait_Queue_Num(void)

{
  (*(code *)PTR_SW_Wait_Queue_Num_00013ffc)();
  return;
}


// ==== entry @ 00010d38 (size~100) ====

/* WARNING: Control flow encountered bad instruction data */

void processEntry entry(undefined4 param_1,undefined1 param_2)

{
  int iVar1;
  undefined1 uStack00000000;
  undefined4 local_18;
  undefined4 local_14;
  undefined4 local_10;
  
  iVar1 = DAT_00010d9c + 0x10d50;
  local_18 = *(undefined4 *)(iVar1 + DAT_00010da0);
  local_14 = *(undefined4 *)(iVar1 + DAT_00010da4);
  local_10 = *(undefined4 *)(iVar1 + DAT_00010da8);
  __libc_init(&param_2,0,*(undefined4 *)(iVar1 + DAT_00010dac),&local_18);
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== FUN_00010db0 @ 00010db0 (size~56) ====

undefined4 FUN_00010db0(undefined4 param_1)

{
  undefined4 uVar1;
  
  uVar1 = __cxa_atexit(param_1,0,DAT_00010de8 + 0x10dd4);
  return uVar1;
}


// ==== FUN_00010dec @ 00010dec (size~36) ====

void FUN_00010dec(undefined2 *param_1)

{
  SW_Wait_Queue_Delete(*(undefined4 *)(param_1 + 6));
  SW_Wait_Queue_Delete(*(undefined4 *)(param_1 + 4));
  SW_Alg_Del_Packet_Array(*(undefined4 *)(param_1 + 2),*param_1);
                    /* WARNING: Could not recover jumptable at 0x00012090. Too many branches */
                    /* WARNING: Treating indirect jump as call */
  (*(code *)(&DAT_00012098 + DAT_00012094))(param_1);
  return;
}


// ==== FUN_00010fc4 @ 00010fc4 (size~140) ====

void FUN_00010fc4(undefined1 param_1)

{
  int iVar1;
  int iVar2;
  int *piVar3;
  undefined1 auStack_494 [128];
  undefined4 local_414;
  undefined2 local_410;
  undefined4 local_408;
  undefined1 local_404;
  int local_14;
  
  piVar3 = *(int **)(DAT_00011054 + 0x10fce + DAT_00011058);
  local_14 = *piVar3;
  memset(&local_414,0,0x400);
  local_408 = 1;
  local_410 = 0x700;
  local_414 = DAT_00011050;
  local_404 = param_1;
  iVar1 = duss_event_send(*(undefined4 *)(DAT_0001105c + 0x10ff8),&local_414);
  if (iVar1 != 0) {
    iVar2 = duss_log_gen_head(0x53,2,auStack_494,0x80,DAT_00011060 + 0x11012,DAT_00011064 + 0x11014,
                              0x46);
    if (iVar2 != 0) {
      duss_log_print(0x53,2,auStack_494,DAT_00011068 + 0x11036,iVar1);
    }
  }
  if (local_14 != *piVar3) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(iVar1);
  }
  return;
}


// ==== FUN_0001106c @ 0001106c (size~694) ====

void FUN_0001106c(int param_1)

{
  short sVar1;
  undefined1 uVar2;
  int iVar3;
  void *__ptr;
  int iVar4;
  int iVar5;
  undefined4 uVar6;
  undefined1 *puVar7;
  short *psVar8;
  int iVar9;
  int *piVar10;
  int *piVar11;
  char *pcVar12;
  int *piVar13;
  undefined8 uVar14;
  undefined4 local_b8;
  undefined4 uStack_b4;
  undefined1 auStack_ac [128];
  int local_2c;
  
  piVar10 = *(int **)(DAT_00011324 + 0x11078 + DAT_00011328);
  uVar6 = *(undefined4 *)(param_1 + 8);
  local_2c = *piVar10;
  iVar3 = duss_log_gen_head(0x53,3,auStack_ac,0x80,DAT_00011330 + 0x11088,DAT_0001132c + 0x1108e,
                            0x16f);
  if (iVar3 != 0) {
    duss_log_print(0x53,3,auStack_ac,DAT_00011334 + 0x110b2);
  }
  iVar3 = SW_Uav_Dsock_Handle_Create(0x2713,0x4e23,100,100);
  if (iVar3 == 0) {
    iVar3 = duss_log_gen_head(0x53,1,auStack_ac,0x80,DAT_00011338 + 0x110d0,DAT_0001133c + 0x110d2,
                              0x176);
    if (iVar3 != 0) {
      duss_log_print(0x53,1,auStack_ac,DAT_00011340 + 0x110f8);
    }
  }
  else {
    __ptr = malloc(0x2800);
    if (__ptr == (void *)0x0) {
      iVar4 = duss_log_gen_head(0x53,1,auStack_ac,0x80,DAT_00011344 + 0x11114,DAT_00011348 + 0x11116
                                ,0x17c);
      if (iVar4 != 0) {
        duss_log_print(0x53,1,auStack_ac,DAT_0001134c + 0x1113c);
      }
    }
    else {
      piVar11 = (int *)(DAT_000113a4 + 0x112e8);
      pcVar12 = (char *)(DAT_000113a8 + 0x112ea);
      piVar13 = (int *)(DAT_000113ac + 0x112ec);
      while (*(char *)(param_1 + 4) != '\0') {
        iVar4 = SW_Uav_Dsock_Recv(iVar3,__ptr,0x2800,100,0);
        if (0 < iVar4) {
          iVar4 = SW_Pro_Uav_Osd_Send(uVar6,__ptr,iVar4,0xffffffff);
          if (*piVar11 == -2) {
            if (iVar4 != -2) {
              iVar5 = duss_log_gen_head(0x53,0,auStack_ac,0x80,DAT_00011350 + 0x1117a,
                                        DAT_00011354 + 0x1117c,0x18b);
              if (iVar5 != 0) {
                duss_log_print(0x53,0,auStack_ac,DAT_00011358 + 0x1119e);
              }
              uVar2 = 1;
              puVar7 = (undefined1 *)(DAT_0001135c + 0x111a8);
LAB_000111e0:
              *puVar7 = uVar2;
              FUN_00010fc4();
            }
          }
          else if (iVar4 == -2) {
            iVar5 = duss_log_gen_head(0x53,0,auStack_ac,0x80,DAT_00011360 + 0x111b4,
                                      DAT_00011364 + 0x111b6,0x191);
            if (iVar5 != 0) {
              duss_log_print(0x53,0,auStack_ac,DAT_00011368 + 0x111d8);
            }
            uVar2 = 0;
            puVar7 = (undefined1 *)(DAT_0001136c + 0x111e2);
            goto LAB_000111e0;
          }
          if (*pcVar12 == '\0') {
            psVar8 = (short *)(DAT_00011370 + 0x111f6);
            sVar1 = *psVar8;
            *(undefined2 *)(DAT_00011374 + 0x111fa) = 0;
            *psVar8 = sVar1 + 1;
            if (sVar1 == 999) {
              *psVar8 = 0;
              duss_osal_get_boot_time(&local_b8);
              iVar9 = DAT_0001137c + 0x11218;
              iVar5 = duss_log_gen_head(0x53,2,auStack_ac,0x80,DAT_00011378 + 0x11216,iVar9,0x1a0);
              if (iVar5 != 0) {
                iVar5 = iVar4;
                uVar14 = __aeabi_uldivmod(local_b8,uStack_b4,1000,0,iVar4);
                duss_log_print(0x53,2,auStack_ac,DAT_00011380 + 0x11250,iVar5,iVar9,uVar14);
              }
            }
          }
          else if (iVar4 < 0) {
            psVar8 = (short *)(DAT_00011384 + 0x11260);
            sVar1 = *psVar8;
            *(undefined2 *)(DAT_00011388 + 0x11266) = 0;
            *psVar8 = sVar1 + 1;
            if ((short)(sVar1 + 1) == 1000) {
              *psVar8 = 0;
              iVar5 = duss_log_gen_head(0x53,0,auStack_ac,0x80,DAT_00011390 + 0x1127e,
                                        DAT_0001138c + 0x1127c,0x1a9);
              if (iVar5 != 0) {
                duss_log_print(0x53,0,auStack_ac,DAT_00011394 + 0x112a0);
              }
            }
            iVar5 = duss_log_gen_head(0x53,2,auStack_ac,0x80,DAT_00011398 + 0x112aa,
                                      DAT_0001139c + 0x112ac,0x1ab);
            if (iVar5 != 0) {
              duss_log_print(0x53,2,auStack_ac,DAT_000113a0 + 0x112d0,iVar4);
            }
          }
          *piVar13 = iVar4;
        }
      }
      free(__ptr);
    }
    SW_Uav_Dsock_Handle_Del(iVar3);
  }
  printf((char *)(DAT_000113b0 + 0x11308),(char *)(DAT_000113b4 + 0x1130a));
  if (local_2c != *piVar10) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(0);
  }
  return;
}


// ==== FUN_000113b8 @ 000113b8 (size~362) ====

void FUN_000113b8(int param_1)

{
  int iVar1;
  void *__ptr;
  int iVar2;
  int iVar3;
  int iVar4;
  int iVar5;
  undefined4 uVar6;
  int *piVar7;
  int iVar8;
  int iVar9;
  undefined1 auStack_ac [128];
  int local_2c;
  
  piVar7 = *(int **)(DAT_00011524 + 0x113c4 + DAT_00011528);
  uVar6 = *(undefined4 *)(param_1 + 8);
  local_2c = *piVar7;
  iVar1 = duss_log_gen_head(0x53,3,auStack_ac,0x80,DAT_00011530 + 0x113d4,DAT_0001152c + 0x113da,
                            0x144);
  if (iVar1 != 0) {
    duss_log_print(0x53,3,auStack_ac,DAT_00011534 + 0x113fe);
  }
  iVar1 = SW_Uav_Dsock_Handle_Create(0x2712,0x4e22,100,100);
  if (iVar1 == 0) {
    iVar1 = duss_log_gen_head(0x53,1,auStack_ac,0x80,DAT_00011538 + 0x1141c,DAT_0001153c + 0x1141e,
                              0x14b);
    if (iVar1 != 0) {
      duss_log_print(0x53,1,auStack_ac,DAT_00011540 + 0x11442);
    }
  }
  else {
    __ptr = malloc(0x2800);
    if (__ptr == (void *)0x0) {
      iVar2 = duss_log_gen_head(0x53,1,auStack_ac,0x80,DAT_00011544 + 0x1145c,DAT_00011548 + 0x1145e
                                ,0x151);
      if (iVar2 != 0) {
        duss_log_print(0x53,1,auStack_ac,DAT_0001154c + 0x11482);
      }
    }
    else {
      iVar2 = DAT_00011550 + 0x114ec;
      iVar8 = DAT_00011554 + 0x114ee;
      iVar9 = DAT_00011558 + 0x114f0;
      while (*(char *)(param_1 + 4) != '\0') {
        iVar3 = SW_Uav_Dsock_Recv(iVar1,__ptr,0x2800,100,0);
        if ((0 < iVar3) && (iVar4 = SW_Pro_Uav_Download_Send(uVar6,__ptr,iVar3,0), iVar4 < 0)) {
          iVar5 = duss_log_gen_head(0x53,2,auStack_ac,0x80,iVar2,iVar8,0x15f);
          if (iVar5 != 0) {
            duss_log_print(0x53,2,auStack_ac,iVar9,iVar3,iVar4);
          }
        }
      }
      free(__ptr);
    }
    SW_Uav_Dsock_Handle_Del(iVar1);
  }
  printf((char *)(DAT_0001155c + 0x11508),(char *)(DAT_00011560 + 0x1150a));
  if (local_2c != *piVar7) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(0);
  }
  return;
}


// ==== FUN_00011564 @ 00011564 (size~538) ====

void FUN_00011564(int param_1)

{
  short sVar1;
  int iVar2;
  int iVar3;
  int iVar4;
  int iVar5;
  short *psVar6;
  int iVar7;
  undefined1 uVar8;
  undefined4 uVar9;
  undefined1 *puVar10;
  int iVar11;
  int *piVar12;
  int *piVar13;
  undefined8 uVar14;
  undefined4 *local_c0;
  undefined4 *local_bc;
  undefined4 local_b8;
  undefined4 uStack_b4;
  undefined1 auStack_ac [128];
  int local_2c;
  
  iVar3 = DAT_00011798;
  iVar2 = DAT_00011794;
  uVar9 = **(undefined4 **)(param_1 + 8);
  piVar12 = *(int **)(DAT_00011780 + 0x11576 + DAT_00011784);
  iVar11 = (*(undefined4 **)(param_1 + 8))[1];
  local_2c = *piVar12;
  local_c0 = (undefined4 *)0x0;
  piVar13 = (int *)(DAT_00011790 + 0x1159c);
  printf((char *)(DAT_0001178c + 0x11594),(char *)(DAT_00011788 + 0x11596));
  do {
    do {
      if (*(char *)(param_1 + 4) == '\0') {
        printf((char *)(DAT_000117f0 + 0x11766),(char *)(DAT_000117f4 + 0x11768));
        if (local_2c != *piVar12) {
                    /* WARNING: Subroutine does not return */
          __stack_chk_fail(0);
        }
        return;
      }
    } while ((local_c0 == (undefined4 *)0x0) &&
            (iVar4 = SW_Wait_Queue_GetData(*(undefined4 *)(iVar11 + 0xc),&local_c0,4,100),
            iVar4 != 0));
    iVar4 = SW_Pro_Uav_Stream_Send(uVar9,*local_c0,local_c0[2],0);
    if (*piVar13 == -2) {
      if (iVar4 != -2) {
        iVar5 = duss_log_gen_head(0x53,0,auStack_ac,0x80,DAT_0001179c + 0x115e2,
                                  DAT_000117a0 + 0x115e4,0xe1);
        if (iVar5 != 0) {
          duss_log_print(0x53,0,auStack_ac,DAT_000117a4 + 0x11604);
        }
        uVar8 = 1;
        puVar10 = (undefined1 *)(DAT_000117a8 + 0x1160e);
LAB_00011644:
        *puVar10 = uVar8;
      }
    }
    else if (iVar4 == -2) {
      iVar5 = duss_log_gen_head(0x53,0,auStack_ac,0x80,DAT_000117ac + 0x1161a,DAT_000117b0 + 0x1161c
                                ,0xe6);
      if (iVar5 != 0) {
        duss_log_print(0x53,0,auStack_ac,DAT_000117b4 + 0x1163c);
      }
      uVar8 = 0;
      puVar10 = (undefined1 *)(DAT_000117b8 + 0x11646);
      goto LAB_00011644;
    }
    if (*(char *)(iVar2 + 0x115a2) == '\0') {
      psVar6 = (short *)(DAT_000117bc + 0x11656);
      sVar1 = *psVar6;
      *(undefined2 *)(DAT_000117c0 + 0x1165a) = 0;
      *psVar6 = sVar1 + 1;
      if (sVar1 == 299) {
        *psVar6 = 0;
        duss_osal_get_boot_time(&local_b8);
        iVar5 = DAT_000117c8 + 0x1167c;
        iVar7 = duss_log_gen_head(0x53,2,auStack_ac,0x80,DAT_000117c4 + 0x1167a,iVar5,0xf4);
        if (iVar7 != 0) {
          iVar7 = iVar4;
          uVar14 = __aeabi_uldivmod(local_b8,uStack_b4,1000,0,iVar4);
          duss_log_print(0x53,2,auStack_ac,DAT_000117cc + 0x116b2,iVar7,iVar5,uVar14);
        }
      }
    }
    else if (iVar4 < 0) {
      psVar6 = (short *)(DAT_000117d0 + 0x116c2);
      sVar1 = *psVar6;
      *(undefined2 *)(DAT_000117d4 + 0x116c6) = 0;
      *psVar6 = sVar1 + 1;
      if ((short)(sVar1 + 1) == 300) {
        *psVar6 = 0;
        iVar5 = duss_log_gen_head(0x53,0,auStack_ac,0x80,DAT_000117dc + 0x116e6,
                                  DAT_000117d8 + 0x116e4,0xfd);
        if (iVar5 != 0) {
          duss_log_print(0x53,0,auStack_ac,DAT_000117e0 + 0x11706);
        }
      }
      iVar5 = duss_log_gen_head(0x53,2,auStack_ac,0x80,DAT_000117e4 + 0x11710,DAT_000117e8 + 0x11712
                                ,0xff);
      if (iVar5 != 0) {
        duss_log_print(0x53,2,auStack_ac,DAT_000117ec + 0x1173a,local_c0[2],iVar4);
      }
    }
    *(int *)(iVar3 + 0x115a4) = iVar4;
    local_bc = local_c0;
    SW_Wait_Queue_PutData(*(undefined4 *)(iVar11 + 8),&local_bc,4,1);
    local_c0 = (undefined4 *)0x0;
  } while( true );
}


// ==== FUN_000117f8 @ 000117f8 (size~338) ====

void FUN_000117f8(int param_1)

{
  int iVar1;
  int iVar2;
  int *piVar3;
  int iVar4;
  undefined4 *local_b8;
  undefined4 *local_b4;
  undefined1 auStack_b0 [12];
  undefined1 auStack_a4 [128];
  int local_24;
  
  piVar3 = *(int **)(DAT_0001194c + 0x11804 + DAT_00011950);
  iVar2 = *(int *)(param_1 + 8);
  local_24 = *piVar3;
  iVar4 = *(int *)(iVar2 + 4);
  iVar1 = duss_log_gen_head(0x53,3,auStack_a4,0x80,DAT_00011958 + 0x11814,DAT_00011954 + 0x11816,
                            0x113);
  if (iVar1 != 0) {
    duss_log_print(0x53,3,auStack_a4,DAT_0001195c + 0x11840);
  }
  iVar1 = SW_Thread_Create(auStack_b0,10,iVar2,DAT_00011960 + 0x1184e);
  if (iVar1 == 0) {
    iVar1 = SW_Uav_Dsock_Handle_Create(0x2711,0x4e21,100,100);
    if (iVar1 == 0) {
      iVar1 = duss_log_gen_head(0x53,1,auStack_a4,0x80,DAT_00011970 + 0x118a2,DAT_00011974 + 0x118a4
                                ,0x122);
      if (iVar1 != 0) {
        duss_log_print(0x53,1,auStack_a4,DAT_00011978 + 0x118c8);
      }
    }
    else {
      local_b8 = (undefined4 *)0x0;
      while (*(char *)(param_1 + 4) != '\0') {
        if (((local_b8 != (undefined4 *)0x0) ||
            (iVar2 = SW_Wait_Queue_GetData(*(undefined4 *)(iVar4 + 8),&local_b8,4,100), iVar2 == 0))
           && (iVar2 = SW_Uav_Dsock_Recv(iVar1,*local_b8,local_b8[1],100,0), 0 < iVar2)) {
          local_b8[2] = iVar2;
          local_b4 = local_b8;
          SW_Wait_Queue_PutData(*(undefined4 *)(iVar4 + 0xc),&local_b4,4,1);
          local_b8 = (undefined4 *)0x0;
        }
      }
      SW_Uav_Dsock_Handle_Del(iVar1);
    }
    SW_Thread_Del(auStack_b0);
  }
  else {
    iVar1 = duss_log_gen_head(0x53,1,auStack_a4,0x80,DAT_00011964 + 0x1185c,DAT_00011968 + 0x1185e,
                              0x118);
    if (iVar1 != 0) {
      duss_log_print(0x53,1,auStack_a4,DAT_0001196c + 0x11882);
    }
  }
  printf((char *)(DAT_0001197c + 0x11930),(char *)(DAT_00011980 + 0x11932));
  if (local_24 != *piVar3) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(0);
  }
  return;
}


// ==== FUN_00011984 @ 00011984 (size~582) ====

void FUN_00011984(char *param_1)

{
  int iVar1;
  undefined4 uVar2;
  undefined2 *__s;
  int *piVar3;
  char *pcVar4;
  undefined1 auStack_a4 [128];
  int local_24;
  
  piVar3 = *(int **)(DAT_00011bd0 + 0x11990 + DAT_00011bd4);
  local_24 = *piVar3;
  if (*param_1 != '\0') {
    iVar1 = duss_log_gen_head(0x53,2,auStack_a4,0x80,DAT_00011bd8 + 0x119a6,DAT_00011bdc + 0x119a8,
                              0x1f5);
    if (iVar1 != 0) {
      duss_log_print(0x53,2,auStack_a4,DAT_00011be0 + 0x119ca);
    }
    uVar2 = 0;
    goto LAB_00011bb6;
  }
  pcVar4 = param_1 + 4;
  iVar1 = SW_Pro_Uav_Entry_Start(pcVar4,0x296f,1,1);
  if (iVar1 == 0) {
    __s = malloc(0x10);
    if (__s != (undefined2 *)0x0) {
      memset(__s,0,0x10);
      uVar2 = DAT_00011bcc;
      *__s = 4;
      iVar1 = SW_Alg_Init_Packet_Array(4,uVar2);
      *(int *)(__s + 2) = iVar1;
      if (iVar1 != 0) {
        iVar1 = SW_Alg_Init_Empty_Wait_Queue(*__s,iVar1,__s + 4);
        if (iVar1 == 0) {
          iVar1 = SW_Wait_Queue_Create(4,4);
          *(int *)(__s + 6) = iVar1;
          if (iVar1 != 0) goto LAB_00011a6e;
          SW_Wait_Queue_Delete(*(undefined4 *)(__s + 4));
        }
        SW_Alg_Del_Packet_Array(*(undefined4 *)(__s + 2),*__s);
      }
      free(__s);
      __s = (undefined2 *)0x0;
    }
LAB_00011a6e:
    *(undefined2 **)(param_1 + 0xc) = __s;
    iVar1 = DAT_00011bf0;
    if (__s != (undefined2 *)0x0) {
      *(undefined2 **)(param_1 + 0x14) = __s;
      *(char **)(param_1 + 0x10) = pcVar4;
      iVar1 = SW_Thread_Create(param_1 + 0x18,10,param_1 + 0x10,iVar1 + 0x11a8c);
      if (iVar1 == 0) {
        iVar1 = SW_Thread_Create(param_1 + 0x24,10,pcVar4,DAT_00011c00 + 0x11ad2);
        if (iVar1 == 0) {
          iVar1 = SW_Thread_Create(param_1 + 0x30,10,pcVar4,DAT_00011c10 + 0x11b18);
          if (iVar1 == 0) {
            iVar1 = SW_Thread_Create(param_1 + 0x3c,10,pcVar4,DAT_00011c20 + 0x11b5a);
            if (iVar1 == 0) {
              *param_1 = '\x01';
              uVar2 = 0;
              goto LAB_00011bb6;
            }
            iVar1 = duss_log_gen_head(0x53,1,auStack_a4,0x80,DAT_00011c24 + 0x11b66,
                                      DAT_00011c28 + 0x11b68,0x21e);
            if (iVar1 != 0) {
              duss_log_print(0x53,1,auStack_a4,DAT_00011c2c + 0x11b8a);
            }
            SW_Thread_Del(param_1 + 0x30);
          }
          else {
            iVar1 = duss_log_gen_head(0x53,1,auStack_a4,0x80,DAT_00011c14 + 0x11b24,
                                      DAT_00011c18 + 0x11b26,0x218);
            if (iVar1 != 0) {
              duss_log_print(0x53,1,auStack_a4,DAT_00011c1c + 0x11b48);
            }
          }
          SW_Thread_Del(param_1 + 0x24);
        }
        else {
          iVar1 = duss_log_gen_head(0x53,1,auStack_a4,0x80,DAT_00011c04 + 0x11ade,
                                    DAT_00011c08 + 0x11ae0,0x212);
          if (iVar1 != 0) {
            duss_log_print(0x53,1,auStack_a4,DAT_00011c0c + 0x11b04);
          }
        }
        SW_Thread_Del(param_1 + 0x18);
      }
      else {
        iVar1 = duss_log_gen_head(0x53,1,auStack_a4,0x80,DAT_00011bf4 + 0x11a98,
                                  DAT_00011bf8 + 0x11a9a,0x20c);
        if (iVar1 != 0) {
          duss_log_print(0x53,1,auStack_a4,DAT_00011bfc + 0x11abe);
        }
      }
      FUN_00010dec(*(undefined4 *)(param_1 + 0xc));
    }
    SW_Pro_Uav_Entry_Stop(pcVar4);
  }
  else {
    iVar1 = duss_log_gen_head(0x53,1,auStack_a4,0x80,DAT_00011be4 + 0x119ee,DAT_00011be8 + 0x119f0,
                              0x1fd);
    if (iVar1 != 0) {
      duss_log_print(0x53,1,auStack_a4,DAT_00011bec + 0x11a18,0x296f);
    }
  }
  uVar2 = 0xffffffff;
LAB_00011bb6:
  if (local_24 != *piVar3) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(uVar2);
  }
  return;
}


// ==== FUN_00011c30 @ 00011c30 (size~964) ====

void FUN_00011c30(void)

{
  int iVar1;
  undefined4 uVar2;
  int iVar3;
  int iVar4;
  int iVar5;
  int *piVar6;
  undefined4 *puVar7;
  int iVar8;
  int iVar9;
  undefined1 *puVar10;
  uint local_654;
  undefined1 auStack_650 [292];
  undefined1 auStack_52c [292];
  char local_408 [4];
  undefined1 auStack_404 [8];
  int local_3fc;
  undefined1 auStack_3f0 [12];
  undefined1 auStack_3e4 [12];
  undefined1 auStack_3d8 [12];
  undefined1 auStack_3cc [460];
  char local_200 [100];
  char local_19c;
  undefined1 local_19b;
  undefined1 local_19a;
  undefined1 local_199;
  undefined1 auStack_198 [96];
  undefined1 auStack_138 [128];
  undefined4 local_b8 [2];
  undefined4 local_b0;
  int local_24;
  int local_1c;
  
  iVar4 = DAT_00011ff4 + 0x11c3c;
  piVar6 = *(int **)(iVar4 + DAT_00011ff8);
  local_1c = *piVar6;
  memset(local_b8,0,0x9c);
  local_24 = DAT_00011ffc + 0x11c5e;
  local_b8[0] = 1;
  local_b0 = 0x160;
  iVar1 = duss_sketch_initialize(local_b8);
  if (iVar1 != 0) {
    fputs((char *)(DAT_00012004 + 0x11c80),(FILE *)(*(int *)(iVar4 + DAT_00012000) + 0xa8));
LAB_00011fd8:
    if (local_1c != *piVar6) {
                    /* WARNING: Subroutine does not return */
      __stack_chk_fail(0xffffffff);
    }
    return;
  }
  iVar1 = duss_log_gen_head(0x53,3,auStack_138,0x80,DAT_00012008 + 0x11c8c,DAT_0001200c + 0x11c8e,
                            0x256);
  if (iVar1 != 0) {
    duss_log_print(0x53,3,auStack_138,DAT_00012018 + 0x11cc0,DAT_00012010 + 0x11cb2,
                   DAT_00012014 + 0x11cb0);
  }
  memset(local_408,0,0x208);
  memset(auStack_650,0,0x124);
  memset(auStack_52c,0,0x124);
  iVar1 = duss_log_gen_head(0x53,3,auStack_138,0x80,DAT_0001201c + 0x11cee,DAT_00012020 + 0x11cf0,
                            0x15);
  if (iVar1 != 0) {
    duss_log_print(0x53,3,auStack_138,DAT_00012024 + 0x11d14);
  }
  uVar2 = duss_sketch_get_config_file_name();
  iVar1 = duss_mb_create_route_table
                    (uVar2,DAT_00012028 + 0x11d26,DAT_0001202c + 73000,&local_654,local_408);
  if (iVar1 == 0) {
    puVar7 = (undefined4 *)(DAT_0001203c + 0x11d6a);
    iVar1 = duss_event_create_client(local_408,local_654 & 0xffff,auStack_650,auStack_52c,0,puVar7);
    if (iVar1 == 0) {
      iVar1 = duss_event_start_client(*puVar7);
      if (iVar1 == 0) {
        iVar1 = duss_log_gen_head(0x53,3,auStack_138,0x80,DAT_00012058 + 0x11df8,
                                  DAT_0001205c + 0x11dfa,0x31);
        if (iVar1 != 0) {
          duss_log_print(0x53,3,auStack_138,DAT_00012060 + 0x11e1e);
        }
        memset(local_408,0,0x48);
        SW_Pro_Uav_Entry_Init(auStack_404);
        iVar1 = SW_Uav_Dsock_Handle_Create(10000,0,1000,1000);
        if (iVar1 != 0) {
          FUN_00011984(local_408);
          memset(local_200,0,100);
          memset(&local_19c,0,100);
          iVar8 = DAT_00012070 + 0x11ea6;
          iVar9 = DAT_00012074 + 0x11ea8;
          iVar4 = DAT_00012078 + 0x11eaa;
          do {
            do {
              iVar3 = SW_Uav_Dsock_Recv(iVar1,local_200,100,1000,0);
            } while (iVar3 < 1);
            if (local_200[0] == '\x01') {
              iVar3 = FUN_00011984(local_408);
              if (iVar3 == 0) {
                local_19b = 0;
              }
              else {
                local_19b = 0xff;
              }
LAB_00011f80:
              puVar10 = &local_19a;
            }
            else {
              if (local_200[0] == '\x02') {
                if (local_408[0] == '\0') {
                  iVar3 = duss_log_gen_head(0x53,3,auStack_138,0x80,DAT_0001207c + 0x11ef0,
                                            DAT_00012080 + 0x11eee,0x236);
                  if (iVar3 != 0) {
                    duss_log_print(0x53,3,auStack_138,DAT_00012084 + 0x11f12);
                  }
                  local_19b = 0;
                }
                else {
                  local_408[0] = '\0';
                  SW_Thread_Del(auStack_3cc);
                  SW_Thread_Del(auStack_3d8);
                  SW_Thread_Del(auStack_3e4);
                  SW_Thread_Del(auStack_3f0);
                  FUN_00010dec(local_3fc);
                  SW_Pro_Uav_Entry_Stop(auStack_404);
                  local_19b = 0;
                }
                goto LAB_00011f80;
              }
              if (((local_200[0] != '\x03') || (local_408[0] == '\0')) ||
                 (iVar3 = SW_Pro_Uav_Stream_Get_Pkt_Status(auStack_404,&local_654,0), iVar3 != 0)) {
                local_19b = 0xff;
                goto LAB_00011f80;
              }
              local_19a = (undefined1)local_654;
              iVar3 = SW_Wait_Queue_Num(*(undefined4 *)(local_3fc + 8));
              local_199 = iVar3 != 0;
              puVar10 = auStack_198;
              local_19b = 0;
            }
            local_19c = local_200[0];
            iVar5 = (int)puVar10 - (int)&local_19c;
            iVar3 = SW_Uav_Dsock_Send(iVar1,&local_19c,iVar5,1000);
            if (((iVar3 < 0) || (iVar3 != iVar5)) &&
               (iVar3 = duss_log_gen_head(0x53,1,auStack_138,0x80,iVar8,iVar9,0x29c), iVar3 != 0)) {
              duss_log_print(0x53,1,auStack_138,iVar4);
            }
          } while( true );
        }
        iVar1 = duss_log_gen_head(0x53,1,auStack_138,0x80,DAT_00012064 + 0x11e4c,
                                  DAT_00012068 + 0x11e4e,0x263);
        if (iVar1 != 0) {
          duss_log_print(0x53,1,auStack_138,DAT_0001206c + 0x11e78);
        }
        goto LAB_00011fd8;
      }
      iVar4 = duss_log_gen_head(0x53,0,auStack_138,0x80,DAT_0001204c + 0x11dc0,
                                DAT_00012050 + 0x11dc2,0x2d);
      if (iVar4 == 0) goto LAB_00011de8;
      iVar4 = DAT_00012054 + 0x11de6;
    }
    else {
      iVar4 = duss_log_gen_head(0x53,0,auStack_138,0x80,DAT_00012040 + 0x11d84,
                                DAT_00012044 + 0x11d86,0x26);
      if (iVar4 == 0) goto LAB_00011de8;
      iVar4 = DAT_00012048 + 0x11dac;
    }
  }
  else {
    iVar4 = duss_log_gen_head(0x53,0,auStack_138,0x80,DAT_00012030 + 0x11d38,DAT_00012034 + 0x11d3a,
                              0x1d);
    if (iVar4 == 0) goto LAB_00011de8;
    iVar4 = DAT_00012038 + 0x11d62;
  }
  duss_log_print(0x53,0,auStack_138,iVar4,iVar1);
LAB_00011de8:
                    /* WARNING: Subroutine does not return */
  exit(-1);
}


// ==== __libc_init @ 00015000 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __libc_init(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== __cxa_atexit @ 00015004 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __cxa_atexit(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Wait_Queue_Delete @ 00015008 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Wait_Queue_Delete(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Alg_Del_Packet_Array @ 0001500c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Alg_Del_Packet_Array(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== free @ 00015010 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void free(void *__ptr)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== __aeabi_unwind_cpp_pr0 @ 00015014 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __aeabi_unwind_cpp_pr0(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== duss_log_gen_head @ 00015018 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void duss_log_gen_head(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== duss_log_print @ 0001501c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void duss_log_print(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Uav_Dsock_Handle_Create @ 00015020 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Uav_Dsock_Handle_Create(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== malloc @ 00015024 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void * malloc(size_t __size)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Pro_Uav_Pro_Recv @ 00015028 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Pro_Uav_Pro_Recv(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== usleep @ 0001502c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int usleep(__useconds_t __useconds)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Uav_Dsock_Send @ 00015030 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Uav_Dsock_Send(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Uav_Dsock_Handle_Del @ 00015034 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Uav_Dsock_Handle_Del(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== printf @ 00015038 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int printf(char *__format,...)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== __stack_chk_fail @ 0001503c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __stack_chk_fail(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== memset @ 00015044 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void * memset(void *__s,int __c,size_t __n)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== duss_event_send @ 00015048 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void duss_event_send(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== __aeabi_unwind_cpp_pr1 @ 0001504c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __aeabi_unwind_cpp_pr1(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== __aeabi_uldivmod @ 00015050 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __aeabi_uldivmod(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Uav_Dsock_Recv @ 00015054 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Uav_Dsock_Recv(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Pro_Uav_Osd_Send @ 00015058 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Pro_Uav_Osd_Send(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== duss_osal_get_boot_time @ 0001505c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void duss_osal_get_boot_time(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Pro_Uav_Download_Send @ 00015060 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Pro_Uav_Download_Send(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Pro_Uav_Stream_Send @ 00015064 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Pro_Uav_Stream_Send(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Wait_Queue_GetData @ 00015068 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Wait_Queue_GetData(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Wait_Queue_PutData @ 0001506c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Wait_Queue_PutData(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Thread_Create @ 00015070 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Thread_Create(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Thread_Del @ 00015074 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Thread_Del(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Pro_Uav_Entry_Start @ 00015078 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Pro_Uav_Entry_Start(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Alg_Init_Packet_Array @ 0001507c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Alg_Init_Packet_Array(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Alg_Init_Empty_Wait_Queue @ 00015080 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Alg_Init_Empty_Wait_Queue(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Wait_Queue_Create @ 00015084 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Wait_Queue_Create(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Pro_Uav_Entry_Stop @ 00015088 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Pro_Uav_Entry_Stop(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== duss_sketch_initialize @ 0001508c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void duss_sketch_initialize(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== fputs @ 00015090 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int fputs(char *__s,FILE *__stream)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== duss_sketch_get_config_file_name @ 00015094 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void duss_sketch_get_config_file_name(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== duss_mb_create_route_table @ 00015098 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void duss_mb_create_route_table(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== duss_event_create_client @ 0001509c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void duss_event_create_client(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== duss_event_start_client @ 000150a0 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void duss_event_start_client(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== exit @ 000150a4 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void exit(int __status)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Pro_Uav_Entry_Init @ 000150a8 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Pro_Uav_Entry_Init(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Pro_Uav_Stream_Get_Pkt_Status @ 000150ac (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Pro_Uav_Stream_Get_Pkt_Status(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== SW_Wait_Queue_Num @ 000150b0 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void SW_Wait_Queue_Num(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


