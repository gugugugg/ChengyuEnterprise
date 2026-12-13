C     Purchase department weekly form. Days are in trading order;
C     the input flag separates closure from a zero sale.
      SUBROUTINE CYMEAN(N,X,USED,AVG,SIGMA)
      IMPLICIT NONE
      INTEGER N, USED(N), J, K
      DOUBLE PRECISION X(N), AVG, SIGMA, CHANGE, SS
      AVG=0D0
      K=0
      SS=0D0
      DO 10 J=1,N
        IF (USED(J).NE.0) THEN
          K=K+1
          CHANGE=X(J)-AVG
          AVG=AVG+CHANGE/DBLE(K)
          SS=SS+CHANGE*(X(J)-AVG)
        ENDIF
   10 CONTINUE
      SIGMA=0D0
      IF (K.GT.1) SIGMA=DSQRT(DMAX1(0D0,SS/DBLE(K-1)))
      END

C     Weekday profiles, fallback to the department average where
C     there are no observations for the selected trading day.
      SUBROUTINE CYWEEK(N,X,USED,WD,BASE,FACTOR)
      IMPLICIT NONE
      INTEGER N,USED(N),WD(N),COUNTS(7),I,J
      DOUBLE PRECISION X(N),BASE,FACTOR(7)
      DO 10 J=1,7
        FACTOR(J)=0D0
        COUNTS(J)=0
   10 CONTINUE
      DO 20 I=1,N
        IF (USED(I).NE.0.AND.X(I).GT.0) THEN
          J=WD(I)+1
          COUNTS(J)=COUNTS(J)+1
          FACTOR(J)=FACTOR(J)+X(I)
        ENDIF
   20 CONTINUE
      DO 30 J=1,7
        IF (COUNTS(J).GT.0.AND.BASE.GT.0D0) THEN
          FACTOR(J)=FACTOR(J)/(BASE*DBLE(COUNTS(J)))
        ELSE
          FACTOR(J)=1D0
        ENDIF
   30 CONTINUE
      END

C     Forecast sparse movers by separating interval and issue size.
      SUBROUTINE CYRARE(N,X,USED,ALPHA,AVG)
      IMPLICIT NONE
      INTEGER N,USED(N),J,GAP,SEEN
      DOUBLE PRECISION X(N),ALPHA,AVG,VOL,DELAY
      VOL=0D0
      DELAY=0D0
      GAP=0
      SEEN=0
      DO 10 J=1,N
        IF (USED(J).NE.0) THEN
          GAP=GAP+1
          IF (X(J).GT.0D0) THEN
            IF (SEEN.EQ.0) THEN
              VOL=X(J)
              DELAY=DBLE(GAP)
              SEEN=1
            ELSE
              VOL=ALPHA*X(J)+(1D0-ALPHA)*VOL
              DELAY=ALPHA*DBLE(GAP)+(1D0-ALPHA)*DELAY
            ENDIF
            GAP=0
          ENDIF
        ENDIF
   10 CONTINUE
      AVG=0D0
      IF (SEEN.EQ.1.AND.DELAY.GT.0D0) AVG=VOL/DELAY
      END

C     Local level and damped slope. The store supplies the weight.
      SUBROUTINE CYTREND(N,X,USED,ALPHA,LEVEL,SLOPE)
      IMPLICIT NONE
      INTEGER N,USED(N),J,K
      DOUBLE PRECISION X(N),ALPHA,LEVEL,SLOPE,OLD,BETA
      BETA=ALPHA*0.5D0
      LEVEL=0D0
      SLOPE=0D0
      K=0
      DO 10 J=1,N
        IF (USED(J).NE.0) THEN
          IF (K.EQ.0) THEN
            LEVEL=X(J)
          ELSE
            OLD=LEVEL
            LEVEL=ALPHA*X(J)+(1D0-ALPHA)*(LEVEL+SLOPE)
            SLOPE=BETA*(LEVEL-OLD)+(1D0-BETA)*SLOPE
          ENDIF
          K=K+1
        ENDIF
   10 CONTINUE
      END

      SUBROUTINE CYDRAW(DAYS,FIRST,BASE,SLOPE,FACTORS,OUT)
      IMPLICIT NONE
      INTEGER DAYS,FIRST,J,K
      DOUBLE PRECISION BASE,SLOPE,FACTORS(7),OUT(DAYS)
      DOUBLE PRECISION ACC,RATE
      ACC=0D0
      RATE=1D0
      DO 10 J=1,DAYS
        K=MOD(FIRST+J-1,7)+1
        ACC=ACC+RATE
        OUT(J)=DMAX1(0D0,BASE+SLOPE*ACC)*FACTORS(K)
        RATE=RATE*0.92D0
   10 CONTINUE
      END
