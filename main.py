import os
import logging
import time
from fastapi import FastAPI, HTTPException, status, Depends
from pydantic import BaseModel, Field, EmailStr
from typing import List
from sqlalchemy import create_engine, Column, Integer, String
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session

# Configurar logging para la trazabilidad solicitada
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("dental_clinic_api")

# Configurar conexión a la base de datos PostgreSQL
# Si 'DATABASE_URL' no existe en el sistema, dará un error KeyError inmediatamente
DATABASE_URL = os.environ["DATABASE_URL"]

# Reintento de conexión a la base de datos (por seguridad en el primer arranque)
engine = None
for i in range(5):
    try:
        logger.info(f"Intentando conectar a la base de datos (intento {i+1}/5)...")
        engine = create_engine(DATABASE_URL)
        # Probar conexión
        with engine.connect() as conn:
            pass
        break
    except Exception as e:
        logger.error(f"Error al conectar a la base de datos: {e}")
        time.sleep(3)

if not engine:
    logger.critical("No se pudo establecer la conexión con la base de datos. Saliendo...")
    raise RuntimeError("Database connection failed")

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Modelo de Base de Datos para el Consultorio Dental
class PacienteDB(Base):
    __tablename__ = "pacientes"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False)
    edad = Column(Integer, nullable=False)
    motivo_consulta = Column(String, nullable=False)

# Crear las tablas en la base de datos
Base.metadata.create_all(bind=engine)

# Dependencia para obtener la sesión de base de datos
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

app = FastAPI(title="Consultorio Dental CRUD API", version="1.0.0")

# Definir modelos Pydantic para validación automática (HTTP 422 si falla)
class PacienteCreate(BaseModel):
    nombre: str = Field(..., min_length=2, description="Nombre completo del paciente")
    email: EmailStr = Field(..., description="Correo electrónico único del paciente")
    edad: int = Field(..., ge=0, le=115, description="Edad válida del paciente")
    motivo_consulta: str = Field(..., min_length=5, description="Motivo de la cita dental")

class PacienteResponse(BaseModel):
    id: int
    nombre: str
    email: str
    edad: int
    motivo_consulta: str

    class Config:
        from_attributes = True

# --- Endpoints CRUD para Pacientes ---

@app.get("/")
def root():
    return {"message": "Bienvenido al sistema del Consultorio Dental API"}

# 1. GET /pacientes - Lista todos los pacientes
@app.get("/pacientes", response_model=List[PacienteResponse])
def listar_pacientes(db: Session = Depends(get_db)):
    logger.info("Petición recibida: GET /pacientes (Listar todos)")
    try:
        pacientes = db.query(PacienteDB).all()
        logger.info(f"Se han recuperado {len(pacientes)} pacientes de la base de datos.")
        return pacientes
    except Exception as e:
        logger.error(f"Error al recuperar pacientes: {e}")
        raise HTTPException(status_code=500, detail="Error interno del servidor")

# 2. GET /pacientes/{paciente_id} - Recupera un paciente específico
@app.get("/pacientes/{paciente_id}", response_model=PacienteResponse)
def obtener_paciente(paciente_id: int, db: Session = Depends(get_db)):
    logger.info(f"Petición recibida: GET /pacientes/{paciente_id}")
    paciente = db.query(PacienteDB).filter(PacienteDB.id == paciente_id).first()
    if not paciente:
        logger.warning(f"Paciente con ID {paciente_id} no encontrado.")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail=f"Paciente con ID {paciente_id} no encontrado"
        )
    logger.info(f"Paciente {paciente.nombre} (ID: {paciente_id}) recuperado exitosamente.")
    return paciente

# 3. POST /pacientes - Crea un nuevo paciente
@app.post("/pacientes", response_model=PacienteResponse, status_code=status.HTTP_201_CREATED)
def crear_paciente(paciente: PacienteCreate, db: Session = Depends(get_db)):
    logger.info(f"Petición recibida: POST /pacientes para crear a {paciente.nombre}")
    
    # Validar si el email ya existe para evitar errores duplicados
    paciente_existente = db.query(PacienteDB).filter(PacienteDB.email == paciente.email).first()
    if paciente_existente:
        logger.warning(f"Intento de registro fallido: el email {paciente.email} ya está registrado.")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, 
            detail="El correo electrónico ya está registrado."
        )

    nuevo_paciente = PacienteDB(
        nombre=paciente.nombre,
        email=paciente.email,
        edad=paciente.edad,
        motivo_consulta=paciente.motivo_consulta
    )
    
    try:
        db.add(nuevo_paciente)
        db.commit()
        db.refresh(nuevo_paciente)
        logger.info(f"Paciente {nuevo_paciente.nombre} registrado exitosamente con ID {nuevo_paciente.id}.")
        return nuevo_paciente
    except Exception as e:
        db.rollback()
        logger.error(f"Error al registrar al paciente: {e}")
        raise HTTPException(status_code=500, detail="Error interno al persistir los datos")

# 4. DELETE /pacientes/{paciente_id} - Borra un paciente específico
@app.delete("/pacientes/{paciente_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_paciente(paciente_id: int, db: Session = Depends(get_db)):
    logger.info(f"Petición recibida: DELETE /pacientes/{paciente_id}")
    paciente = db.query(PacienteDB).filter(PacienteDB.id == paciente_id).first()
    if not paciente:
        logger.warning(f"Intento fallido de eliminación: paciente con ID {paciente_id} no existe.")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail=f"Paciente con ID {paciente_id} no encontrado"
        )
    
    try:
        db.delete(paciente)
        db.commit()
        logger.info(f"Paciente con ID {paciente_id} eliminado exitosamente de la base de datos.")
        return None
    except Exception as e:
        db.rollback()
        logger.error(f"Error al eliminar al paciente con ID {paciente_id}: {e}")
        raise HTTPException(status_code=500, detail="Error al eliminar los datos")