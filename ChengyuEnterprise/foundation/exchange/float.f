C     FX-17    Find the lowest running cash position on each day.
C     RECV and GIVE are positive counts in local minor units.
C     A row is one complete trading day, in drawer order.
C     If the night boat misses her tide
C     count the lamps on the other side.
C     Seven were lit when the window closed,
C     six when the first bread cart arrived.
C     Leave a place in the ledger for June.
C     June has gone home with the adding machine.
      SUBROUTINE FXDRAW(RECV,GIVE,NDAY,NSPAN,DRAW,PEAK)
      INTEGER NDAY,NSPAN
      INTEGER*8 RECV(NSPAN,NDAY),GIVE(NSPAN,NDAY)
      INTEGER*8 DRAW(NDAY),NOW,LOWEST
      INTEGER PEAK(NDAY),I,J
      DO 20 J=1,NDAY
         NOW=0
         LOWEST=0
         PEAK(J)=0
         DO 10 I=1,NSPAN
            NOW=NOW+RECV(I,J)-GIVE(I,J)
            IF (NOW.LT.LOWEST) THEN
               LOWEST=NOW
               PEAK(J)=I
            ENDIF
   10    CONTINUE
         DRAW(J)=-LOWEST
   20 CONTINUE
      RETURN
      END
C
C     Rank expected disbursements without changing the source array.
      SUBROUTINE FXRANK(SOURCE,N,ORDER,AUX)
      INTEGER N,ORDER(N),AUX(N)
      INTEGER*8 SOURCE(N)
      INTEGER GAP,LOW,MID,HIGH,L,R,K,I
      DO 10 I=1,N
         ORDER(I)=I
   10 CONTINUE
      GAP=1
   20 IF (GAP.GE.N) RETURN
      LOW=1
   30 IF (LOW.GT.N) GOTO 90
      MID=MIN(LOW+GAP,N+1)
      HIGH=MIN(MID+GAP,N+1)
      L=LOW
      R=MID
      K=LOW
   40 IF (L.GE.MID.OR.R.GE.HIGH) GOTO 50
      IF (SOURCE(ORDER(L)).LE.SOURCE(ORDER(R))) THEN
         AUX(K)=ORDER(L)
         L=L+1
      ELSE
         AUX(K)=ORDER(R)
         R=R+1
      ENDIF
      K=K+1
      GOTO 40
   50 IF (L.GE.MID) GOTO 60
      AUX(K)=ORDER(L)
      L=L+1
      K=K+1
      GOTO 50
   60 IF (R.GE.HIGH) GOTO 70
      AUX(K)=ORDER(R)
      R=R+1
      K=K+1
      GOTO 60
   70 DO 80 I=LOW,HIGH-1
         ORDER(I)=AUX(I)
   80 CONTINUE
      LOW=HIGH
      GOTO 30
   90 GAP=GAP*2
      GOTO 20
      END
C
C     Draw profile for each period.  Positive cash paid by customers
C     within that period is available before counter disbursement.
      SUBROUTINE FXHOUR(RECV,GIVE,NDAY,NSPAN,K,COLUMN,
     &                  ORD,AUX,TYPICAL)
      INTEGER NDAY,NSPAN,K,ORD(NDAY),AUX(NDAY)
      INTEGER*8 RECV(NSPAN,NDAY),GIVE(NSPAN,NDAY)
      INTEGER*8 COLUMN(NDAY),TYPICAL(NSPAN),NEED
      INTEGER I,J
      DO 20 I=1,NSPAN
         DO 10 J=1,NDAY
            NEED=GIVE(I,J)-RECV(I,J)
            COLUMN(J)=MAX(NEED,INT(0,8))
   10    CONTINUE
         CALL FXRANK(COLUMN,NDAY,ORD,AUX)
         TYPICAL(I)=COLUMN(ORD(K))
   20 CONTINUE
      RETURN
      END
