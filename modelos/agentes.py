from langchain_milvus import Milvus
from langchain_core.documents import Document
from typing_extensions import List, TypedDict
from langchain.tools import tool
from typing import Literal, Dict, Optional, Any, Annotated
from langchain_huggingface import HuggingFaceEmbeddings
from langchain.chat_models import init_chat_model
from langchain_core.tools import tool
from langchain.messages import SystemMessage, HumanMessage, ToolMessage, AIMessage
from langgraph.graph import END, MessagesState
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import Command, interrupt
from openai import BadRequestError
# from langchain_ollama.chat_models import ChatOllama
from operator import add
from flask import session
from db.db import PostgresDB
import requests
import os
import pandas as pd
from datetime import timedelta, date
import numpy as np
import json
import uuid
from controladores.algoritmo_ml import AlgoritmoMLControlador
from funciones.algoritmos import getInfoLugar, norm, fuzzy_lookup
from funciones.funciones import completarDias, getRandomDF, determinarSemanaActual, generarDF
from data.globals import EVENT_BUFFERS

class State(TypedDict):
    messages: Annotated[list[Any], add]
    datos: Dict[str, Any]

class AgentesModelo:
    def __init__(self, app):
        self.db = PostgresDB(app, os.getenv("PG_DBSB"))
        self.embeddings = HuggingFaceEmbeddings(
            model_name=os.getenv("EMBEDDING_MODEL"),
            model_kwargs={'device': 'cpu'},
            encode_kwargs={'device': 'cpu', 'batch_size': 32}
        )
        self.vector_store = Milvus(
            embedding_function=self.embeddings,
            connection_args={"uri": os.getenv("VS_RUTA")},
            index_params={"index_type": "FLAT", "metric_type": "L2"},
        )
        self.llm = init_chat_model("gpt-4o")
        # self.llm = ChatOllama(model="qwen3:8b", base_url="http://172.16.188.56:3002/", temperature=0.2)
        self.data = self.leerJSONEdificios()
        self.controladorAlgoritmoML = AlgoritmoMLControlador()

    def getURIDB(self):
        return self.db.uri
    
    def leerJSONEdificios(self):
        ruta = os.getenv('EDIFICIOS_RUTA')
        with open(ruta, 'r', encoding='utf-8') as f:
            return json.load(f)  # data es una lista de dicts
    
    def getIdHilo(self):
        idHilo = uuid.uuid4()
        return idHilo
    
    def getTools(self):
        @tool(
            "clasificador_edificios",
            parse_docstring=True,
            description=(
                "Extrae nombre del edificio, nombre del piso y nombre del ambiente, fechas de inicio y fin en formato YYYY-MM-DD."
                "Utiliza esta tool cuando se desee consultar por el consumo de edificio, piso y ambiente."
            ),
        )
        def clasificador_edificios(
            edificio: str, piso: str, ambiente: str, fecha_inicio: Optional[str] = '', fecha_fin: Optional[str] = ''
        ) -> Dict[str, str]:
            """Extrae nombre del edificio, del piso y del ambiente.

            Args:
                edificio (str): Nombre del edificio.
                piso (str): Nombre del piso.
                ambiente (str): Nombre del ambiente.
                fecha_inicio (Optional[str]): Fecha de inicio. (Si no encuentras fecha de inicio, puede quedar vacio)
                fecha_fin (Optional[str]): Fecha de fin. (Si no encuentras fecha de fin, puede quedar vacio)

            Returns:
                Dict[str, str]: Un diccionario de forma {'edificio': 'nombre_edificio', 'piso':'nombre_piso', 'ambiente': 'nombre_ambiente', 'fecha_inicio': 'fecha_inicio', 'fecha_fin': 'fecha_fin'}.
            """
            print("🧮  Invocando clasificador tool")
            resultado = {
                'edificio': edificio, 'piso':piso, 'ambiente': ambiente, 'fecha_inicio': fecha_inicio, 'fecha_fin': fecha_fin
            }
            
            return resultado

        @tool(
            "prediccion_consumo",
            parse_docstring=True,
            description=(
                "Clasifica cada dia de la semana con las etiquetas 'feriado', 'especial', 'normal'; ademas, extrae nombre del edificio, del piso y del ambiente."
                "Utiliza esta tool cuando se desee consultar la prediccion a futuro del consumo."
            ),
        )
        def prediccion_consumo(
            edificio: str, piso: str, ambiente: str,
            lunes: Literal["feriado", "especial", "normal"] = "normal", 
            martes: Literal["feriado", "especial", "normal"] = "normal", 
            miercoles: Literal["feriado", "especial", "normal"] = "normal", 
            jueves: Literal["feriado", "especial", "normal"] = "normal", 
            viernes: Literal["feriado", "especial", "normal"] = "normal", 
            sabado: Literal["feriado", "especial", "normal"] = "normal", 
            domingo: Literal["feriado", "especial", "normal"] = "normal"
        ) -> Dict[str, str]:
            """
            Clasifica cada día de la semana con las etiquetas 'feriado', 'especial', 'normal'; ademas, extrae nombre del edificio, del piso y del ambiente.

            Args:
                edificio (str): Nombre del edificio.
                piso (str): Nombre del piso.
                ambiente (str): Nombre del ambiente.
                lunes (Literal["feriado", "especial", "normal"]): Novedad del día lunes (si no se especifica, etiquetaras como 'normal').
                martes (Literal["feriado", "especial", "normal"]): Novedad del día martes (si no se especifica, etiquetaras como 'normal').
                miercoles (Literal["feriado", "especial", "normal"]): Novedad del día miércoles (si no se especifica, etiquetaras como 'normal').
                jueves (Literal["feriado", "especial", "normal"]): Novedad del día jueves (si no se especifica, etiquetaras como 'normal').
                viernes (Literal["feriado", "especial", "normal"]): Novedad del día viernes (si no se especifica, etiquetaras como 'normal').
                sabado (Literal["feriado", "especial", "normal"]): Novedad del día sábado (si no se especifica, etiquetaras como 'normal').
                domingo (Literal["feriado", "especial", "normal"]): Novedad del día domingo (si no se especifica, etiquetaras como 'normal').

            Returns
                Dict[str, str]: Diccionario con la novedad asignada a cada día.
            """
            print("🧮  Invocando clasificador tool")
            resultado = {
                'edificio': edificio, 'piso':piso, 'ambiente': ambiente, 'lunes': lunes, 'martes':martes, 'miercoles': miercoles, 'jueves': jueves, 'viernes': viernes, 'sabado': sabado, 'domingo': domingo
            }
            
            return resultado

        @tool("retrieve", response_format="content_and_artifact")
        def retrieve(query: str):
            """Retrieve information related to a query."""
            retrieved_docs = self.vector_store.similarity_search(query, k=2)
            serialized = "\n\n".join(
                (f"Source: {doc.metadata}\nContent: {doc.page_content}")
                for doc in retrieved_docs
            )
            return serialized, retrieved_docs
        
        return clasificador_edificios, prediccion_consumo, retrieve
    
    def getNodos(self, END, START):
        # Obtener tools para el llm
        clasificador_edificios, prediccion_consumo, retrieve = self.getTools()
        
        # Step 1: Generate an AIMessage that may include a tool-call to be sent.
        def consulta_usuario(state: State):
            """Generate tool call for retrieval or respond."""
            msg_final = []
            llm_with_tools = self.llm.bind_tools([retrieve, clasificador_edificios, prediccion_consumo])
            response = llm_with_tools.invoke(state["messages"])
            msg_final = [response]
            # try:
            #     response = llm_with_tools.invoke(state["messages"])
            #     msg_final = [response]
            # except BadRequestError as e:
            #     ultimoMensaje = state["messages"][-1]
            #     ultimoMensajeTC = getattr(ultimoMensaje, "tool_calls", None)
                
            #     if ultimoMensajeTC:
                    
            #         res_tool_call = ToolMessage(
            #             content='Extrajiste los datos correctamente', 
            #             name=ultimoMensajeTC[0]['name'],
            #             tool_call_id=ultimoMensajeTC[0]['id']
            #         )
            #         mensajes = state["messages"] + [res_tool_call]
            #         response = llm_with_tools.invoke(mensajes)
            #         msg_final = [res_tool_call, response]
            #     else:
            #         response = llm_with_tools.invoke(mensajes)
            #         msg_final = [response]
            #response = llm.invoke(state["messages"])
            # State appends messages to state instead of overwriting
            return {"messages": msg_final, "datos": state['datos'] if state['datos'] else {}}
        
        def tools_node(state: State):
            """Ejecuta la herramienta retrieve y devuelve el ToolMessage."""
            message = state["messages"][-1]
            tool_call = message.tool_calls[0]
            
            if tool_call['name'] == 'retrieve':
                # Ejecutar retrieve y obtener el contenido
                query = tool_call['args'].get('query', '')
                retrieved_docs = self.vector_store.similarity_search(query, k=2)
                serialized = "\n\n".join(
                    (f"Source: {doc.metadata}\nContent: {doc.page_content}")
                    for doc in retrieved_docs
                )
                
                # Crear ToolMessage con el mismo tool_call_id
                tool_message = ToolMessage(
                    content=serialized,
                    name='retrieve',
                    tool_call_id=tool_call['id']
                )
                
                return {"messages": [tool_message], "datos": state['datos'] if state['datos'] else {}}
            
            return {"messages": [], "datos": state['datos'] if state['datos'] else {}}
        
        def get_intencion(state: State) -> Command[Literal[END, "tools", "nodo_consumo", "nodo_prediccion", "generate"]]:
            """Generate tool call for retrieval or respond."""
            print("\nSTATE: ", state["messages"], "\n")
            message = state["messages"][-1]
            next_msg = {"messages": [], "datos": state['datos'] if state['datos'] else {}}
            next_node = END
            if message.tool_calls:
                tool_call = message.tool_calls[0]

                if tool_call['name'] == 'clasificador_edificios':
                    print("Argumentos: ", tool_call["args"])
                    print("Se dirige a nodo consumo")
                    next_node = "nodo_consumo"
                    
                elif tool_call['name'] == 'prediccion_consumo':
                    print("Argumentos: ", tool_call["args"])
                    next_node = "nodo_prediccion"
                    
                elif tool_call['name'] == 'retrieve':
                    print("Argumentos: ", tool_call["args"])
                    next_node = "tools"
                    
                else:
                    next_node = END
                
            else:
                print("Normal: ", message)
            
            return Command(
                update = next_msg,
                goto = next_node
            )
        
        
        def generate(state: State):
            """Generate answer."""
            print("\nSTATE: ", state["messages"], "\n")
            # Get generated ToolMessages
            recent_tool_messages = []
            for message in reversed(state["messages"]):
                if message.type == "tool":
                    recent_tool_messages.append(message)
                else:
                    break
            tool_messages = recent_tool_messages[::-1]

            # Format into prompt
            docs_content = "\n\n".join(doc.content for doc in tool_messages)
            system_message_content = (
                "Eres un asistente para tareas de preguntas y respuestas."
                "Usa las siguientes partes del contexto recuperado para responder la pregunta."
                "Si no sabes la respuesta, di que no lo sabes."
                "Usa un máximo de tres oraciones y mantén la respuesta concisa."
                "\n\n"
                f"{docs_content}"
            )
            print("Prompt: ", system_message_content)
            conversation_messages = [
                message
                for message in state["messages"]
                if message.type in ("human", "system")
                or (message.type == "ai" and not message.tool_calls)
            ]
            prompt = [SystemMessage(system_message_content)] + conversation_messages

            # Run
            response = self.llm.invoke(prompt)
            return {"messages": [response], "datos": {}}
        
        def nodo_consumo(state: State):
            message = state["messages"][-1]
            datos_consumo = state['datos']
            tool_call = message.tool_calls[0]

            print("Entrada a nodo consumo")
            print("\nSTATE: ", state["messages"], "\n")
            parametros = {
                'edificio': norm(tool_call["args"].get('edificio', '')), 
                'piso': norm(tool_call["args"].get('piso', '')), 
                'ambiente': norm(tool_call["args"].get('ambiente', '')), 
                'fechainicio': tool_call["args"].get('fecha_inicio', ''), 
                'fechafin': tool_call["args"].get('fecha_fin', '')
            }
            print("\nParametros extraidos:")
            print(parametros)

            info = getInfoLugar(parametros, self.data)
            print("\nInfo extraida:")
            print(info)
            
            res_tool_call = ToolMessage(
                content='Extrajiste los datos correctamente', 
                name=tool_call['name'],
                tool_call_id=tool_call['id']
            )
            
            next_msg = {"messages": [res_tool_call], "datos": {}}
            if info['ok']:

                params = info['datos'][0]

                datos = self.getConsumoEdificios(params['edificio']['id'], params['piso']['id'], params['ambiente']['id'], params['fecha_inicio'], params['fecha_fin'])
                print("\nDatos consumo obtenidos:")
                print(datos)
                # Si todo OK -> guardar datos en sesion -> Avanzar a nodo decision
                if datos['res']:
                    datos['data']['params'] = {
                        'idEdificio': params['edificio']['id'], 'edificio':params['edificio']['nombre'],  
                        'idPiso': params['piso']['id'], 'piso':params['piso']['nombre'], 
                        'idAmbiente': params['ambiente']['id'], 'ambiente':params['ambiente']['nombre'], 
                        'fechaInicio': params['fecha_inicio'], 'fechaFin': params['fecha_fin']
                    }
                    
                    EVENT_BUFFERS[session['hilo']].put_nowait({
                        "nombre": "solicita_datos_consumo",
                        "valor": datos['data']
                    })

                    #sesion['info']['consumo'] = datos['data']

                    #memory.put('abc123', 'datos_consumo', datos['data'])
                    datos_consumo['consumo'] = datos['data']

                    system_message = {
                        'role': 'system',
                        'content': """
                            Eres un asistente util capaz de predecir el consumo a futuro para la siguiente semana, y para ello 
                            necesitas saber datos como el nombre del edificio, el nombre del piso y el nombre del ambiente de donde 
                            obtendras los valores de consumo actual, aparte de eso, necesitas saber que dias seran feriado o de evento 
                            especial la siguiente semana.
                        """
                    }
                    user_message = {"role": "user", "content": f"Ya conoces la siguiente informacion: el edificio es {parametros['edificio']}, el piso es {parametros['piso']} y el ambiente es {parametros['ambiente']}. Debes preguntarle al usuario que dias con novedades habra para la siguiente semana para poder calcular la prediccion."}
                
                    res_human = HumanMessage(content=user_message['content'])
                    response = self.llm.invoke([system_message, user_message])
                    # res_ai = AIMessage(content=response.content)
                    
                    next_msg = {"messages": [res_tool_call, res_human, response], "datos": datos_consumo}
                    next_node = "conector_consumo_prediccion"
                else:
                    system_message = {
                        'role': 'system', 
                        'content': """
                            Eres un asistente de consumo energetico, y te encargas de notificar al usuario sobre los errores de consulta del usuario o del mismo sistema.
                            Responderas en base a la conversacion.
                        """
                    }
                    user_message = {"role": "user", "content": datos['observacion']}
                    response = self.llm.invoke([system_message, user_message])
                    #response.id = state["messages"][-1].id

                    res_human = HumanMessage(content=user_message['content'])
                    #res_ai = AIMessage(content=response.content)
                    
                    next_msg = {"messages": [res_tool_call, res_human, response], "datos": datos_consumo}
            else:
                system_message = {
                    'role': 'system', 
                    'content': """
                        Eres un asistente de consumo energetico, y te encargas de notificar al usuario sobre los errores de consulta del usuario o del mismo sistema.
                        Responderas en base a la conversacion.
                    """
                }
                user_message = {"role": "user", "content": info['datos']}
                response = self.llm.invoke([system_message, user_message])
                #response.id = state["messages"][-1].id

                res_human = HumanMessage(content=user_message['content'])
                #res_ai = AIMessage(content=response.content)
                
                next_msg = {"messages": [res_tool_call, res_human, response], "datos": datos_consumo}

            # Validador de extractor de entidades en caso de que fuera falso -> avanzar a nodo bucle
            return next_msg
        
        def nodo_consumoxd(state: State) -> Command[Literal[END, "conector_consumo_prediccion"]]:
            message = state["messages"][-1]
            datos_consumo = state['datos']
            tool_call = message.tool_calls[0]

            print("Entrada a nodo consumo")
            print("\nSTATE: ", state["messages"], "\n")
            parametros = {
                'edificio': norm(tool_call["args"].get('edificio', '')), 
                'piso': norm(tool_call["args"].get('piso', '')), 
                'ambiente': norm(tool_call["args"].get('ambiente', '')), 
                'fechainicio': tool_call["args"].get('fecha_inicio', ''), 
                'fechafin': tool_call["args"].get('fecha_fin', '')
            }

            info = getInfoLugar(parametros, self.data)
            print(info)

            params = info['datos'][0]

            datos = self.getConsumoEdificios(params['edificio']['id'], params['piso']['id'], params['ambiente']['id'], params['fecha_inicio'], params['fecha_fin'])
            
            res_tool_call = ToolMessage(
                content='Extrajiste los datos correctamente', 
                name=tool_call['name'],
                tool_call_id=tool_call['id']
            )
            next_msg = {"messages": [res_tool_call], "datos": {}}
            next_node = END
            # Si todo OK -> guardar datos en sesion -> Avanzar a nodo decision
            if datos['res']:
                datos['data']['params'] = {
                    'idEdificio': params['edificio']['id'], 'edificio':params['edificio']['nombre'],  
                    'idPiso': params['piso']['id'], 'piso':params['piso']['nombre'], 
                    'idAmbiente': params['ambiente']['id'], 'ambiente':params['ambiente']['nombre'], 
                    'fechaInicio': params['fecha_inicio'], 'fechaFin': params['fecha_fin']
                }
                
                EVENT_BUFFERS[session['hilo']].put_nowait({
                    "nombre": "solicita_datos_consumo",
                    "valor": datos['data']
                })

                #sesion['info']['consumo'] = datos['data']

                #memory.put('abc123', 'datos_consumo', datos['data'])
                datos_consumo['consumo'] = datos['data']

                system_message = {
                    'role': 'system',
                    'content': """
                        Eres un asistente util capaz de predecir el consumo a futuro para la siguiente semana, y para ello 
                        necesitas saber datos como el nombre del edificio, el nombre del piso y el nombre del ambiente de donde 
                        obtendras los valores de consumo actual, aparte de eso, necesitas saber que dias seran feriado o de evento 
                        especial la siguiente semana.
                    """
                }
                user_message = {"role": "user", "content": f"Ya conoces la siguiente informacion: el edificio es {parametros['edificio']}, el piso es {parametros['piso']} y el ambiente es {parametros['ambiente']}. Debes preguntarle al usuario que dias con novedades habra para la siguiente semana para poder calcular la prediccion."}
            
                response = self.llm.invoke([system_message, user_message])
                res_human = HumanMessage(content=user_message['content'])
                # res_ai = AIMessage(content=response.content)
                
                next_msg = {"messages": [res_tool_call, res_human, response], "datos": datos_consumo}
                next_node = "conector_consumo_prediccion"
            else:
                system_message = {
                    'role': 'system', 
                    'content': """
                        Eres un asistente de consumo energetico, y te encargas de notificar al usuario sobre los errores de consulta del usuario o del mismo sistema.
                        Responderas en base a la conversacion.
                    """
                }
                user_message = {"role": "user", "content": datos['observacion']}
                response = self.llm.invoke([system_message, user_message])
                #response.id = state["messages"][-1].id

                res_human = HumanMessage(content=user_message['content'])
                #res_ai = AIMessage(content=response.content)
                
                next_msg = {"messages": [res_tool_call, res_human, response], "datos": datos_consumo}
                next_node = END

            # Validador de extractor de entidades en caso de que fuera falso -> avanzar a nodo bucle
            return Command(
                update = next_msg,
                goto = next_node
            )
        
        def conector_consumo_prediccion(state: State): # -> Command[Literal[END, "nodo_prediccion"]]:
            message = state["messages"][-1]
            datos_consumo = state['datos']
            
            print("Entrando a nodo conector entre consumo y prediccion")
            print("\nSTATE: ", state["messages"], "\n")
            #print("Respuesta a pregunta", message)
            
            admin = interrupt("dias_novedad")

            #parametros = sesion['info']['consumo']['params']
            txt_adicional = ""
            if datos_consumo and datos_consumo['consumo']:
                parametros = datos_consumo['consumo']['params']
                txt_adicional = f"El edificio es {parametros['edificio']}, el piso es {parametros['piso']} y el ambiente es {parametros['ambiente']}"
            # user_message = {"role": "user", "content": f"""
            #     En este punto de la conversacion, el usuario tiene que mencionarte un dia o varios dias de la semana con novedades (si es feriado, especial o normal).
            #     En caso de que el usuario mencione al menos un dia entenderas que el desea saber la prediccion para la siguiente semana con esos dias de novedad.
            #     Adicional a esa informacion de los dias, tienes datos como que el edificio es {parametros['edificio']}, el piso es {parametros['piso']} y el ambiente es {parametros['ambiente']}."""}
            system_message = {
                'role': 'system',
                'content': """Eres un asistente util, tu objetivo sera intuir que el usuario necesita saber la prediccion del consumo de la siguiente semana o si es algo diferente.
                    Determinaras si el usuario quiere saber la prediccion a futuro cuando te mencione si uno o varios dias seran feriado, especial o dia normal.
                    Si el usuario responde o pregunta por algo diferente, entonces intuiras que su intencion no es saber el consumo a futuro."""
            }
            # user_message = {"role": "user", "content": f"Deseo saber cual sera la prediccion para la siguiente semana, sabiendo que {admin}. {txt_adicional}"}
            user_message = {"role": "user", "content": f"Consulta del usuario: {admin}"}
            
            #print(user_message)
            
            llm_with_tools = self.llm.bind_tools([prediccion_consumo])
            response = llm_with_tools.invoke([system_message, user_message])
            
            print(response)
            
            # res_human = HumanMessage(content=user_message['content'])
            # all_msgs = [res_human, response]
            #response = llm.invoke([system_message])
            #response.id = state["messages"][-1].id

            # next_node = END
            res_human = [HumanMessage(content=admin)]
    
            if response.tool_calls:
                print("Tool en consumo nodo")
                tool_call = response.tool_calls[0]
                
                if tool_call['name'] == 'prediccion_consumo':
                    print("Argumentos: ", tool_call["args"])
                    print("Se dirige a nodo prediccion desde nodo conector")
                    # next_node = "nodo_prediccion"
                    user_message = {"role": "user", "content": f"Deseo saber cual sera la prediccion para la siguiente semana, sabiendo que {admin}. {txt_adicional}"}
                    res_human = [HumanMessage(content=user_message['content'])]
                
            return {"messages": res_human, "datos": datos_consumo}
        
        def nodo_prediccion(state: State):
            message = state["messages"][-1]
            datos_consumo = state['datos']
            tool_call = message.tool_calls[0]
            print("Entrada a nodo prediccion")
            
            print("\nSTATE: ", state["messages"], "\n")

            res_tool_call = ToolMessage(
                content='Extrajiste los datos correctamente', 
                name=tool_call['name'],
                tool_call_id=tool_call['id']
            )

            next_msg = [res_tool_call]
    
            fecha = date.today()
            #Determinar las fechas de las semanas
            lunes_semana_actual, domingo_semana_siguiente, inicio_semana_nueva = determinarSemanaActual(fecha)
            data_semana_consumo = getRandomDF(lunes_semana_actual, inicio_semana_nueva)
            
            ## Proceso de conversion de datos a dataframe y calculo de prediccion
            
            params = ('','','')
            params_ids = (0,0,0)
            if 'consumo' in state['datos'] and state['datos']['consumo']:
                p = state['datos']['consumo']['params']
                params = (p['edificio'], p['piso'], p['ambiente'])
                params_ids = (p['idEdificio'], p['idPiso'], p['idAmbiente'])
            else:
                parametros = {
                    'edificio': norm(tool_call["args"].get('edificio')), 
                    'piso': norm(tool_call["args"].get('piso')), 
                    'ambiente': norm(tool_call["args"].get('ambiente')) 
                }

                info = getInfoLugar(parametros, self.data)

                p = info['datos'][0]
                params = (p['edificio']['nombre'], p['piso']['nombre'], p['ambiente']['nombre'])
                params_ids = (p['edificio']['id'], p['piso']['id'], p['ambiente']['id'])
            
            datos_pred = self.getConsumoEdificios(*params_ids, tipo='prediccion')

            datos_dias = [
                ('lunes', tool_call["args"].get('lunes', 'normal')), 
                ('martes', tool_call["args"].get('martes', 'normal')), 
                ('miercoles', tool_call["args"].get('miercoles', 'normal')), 
                ('jueves', tool_call["args"].get('jueves', 'normal')), 
                ('viernes', tool_call["args"].get('viernes', 'normal')), 
                ('sabado', tool_call["args"].get('sabado', 'normal')), 
                ('domingo', tool_call["args"].get('domingo', 'normal'))
            ]

            data_generada = generarDF(datos_dias, inicio_semana_nueva)

            data_nueva = pd.concat([data_semana_consumo, data_generada], axis=0)
            fechas_prediccion = (lunes_semana_actual, domingo_semana_siguiente, inicio_semana_nueva)

            df_full_ambiente = datos_pred['data']['datos']
            # df_full_ambiente = pd.read_json(str(os.getenv('DATA_RUTA', './data/datos_completos_19nov.json')))
            datos_prediccion_ambiente = self.controladorAlgoritmoML.predecirConsumo(df_full_ambiente,data_nueva,fechas_prediccion)

            if datos_prediccion_ambiente:
                cant_dias = -14 + (fecha.weekday() + 1) #prediccion semana actual y siguiente semana desde el siguiente dia
                datos_ultima_semana_ambiente = datos_prediccion_ambiente[cant_dias:]

                EVENT_BUFFERS[session['hilo']].put_nowait({
                    "nombre": "solicita_prediccion",
                    "valor": datos_ultima_semana_ambiente
                })

                # Calculo de la prediccion
                response = None
                #parametros = memory.get('abc123', "datos_consumo")
                if 'consumo' in state['datos'] and state['datos']['consumo']:
                    prompt = f"""
                        Eres un asistente experto en análisis energético. A continuación te proporcionaré datos de consumo energético extraídos de una base de datos, correspondientes a un edificio durante un rango específico de fechas. Tu tarea es:
                
                        1. Analizar el consumo energético total y promedio diario dentro del rango de fechas proporcionado.
                        2. Detectar posibles anomalías o picos elevados de consumo.
                        3. Identificar ambientes o días con consumos inusuales.
                        4. Sugerir recomendaciones prácticas para optimizar el consumo energético, basándote en los patrones observados. Hazlo lo mas resumido posible.
                    """
                    system_message = {
                        "role": "system",
                        "content": prompt,
                    }
                    
                    parametros = state['datos']['consumo']
                    datosConsumoStr = "\n".join([f"{dc['fecha']} | {parametros['params']['ambiente']} | {dc['kilovatio']}" for dc in parametros['datos']['datos']])
                    user_message = {
                        'role': 'user',
                        "content": f"""
                            Los datos a analizar son los siguientes (formato: fecha, ambiente, consumo_kwh):
                
                            Fecha | Ambiente | Consumo\n
                            {datosConsumoStr}
                    
                            El rango de fechas es: {parametros['datos']['datos'][0]['fecha']} a {parametros['datos']['datos'][-1]['fecha']}.
                    
                            No menciones las tareas, solo tus respuestas
                        """,
                    }
                    
                    response = self.llm.invoke([system_message, user_message])
                    # response.id = state["messages"][-1].id
                    
                    res_human = HumanMessage(content=user_message['content'])
                    next_msg.append(res_human)
                    next_msg.append(response)
                    
                    datos_consumo.pop('consumo')
                else:
                    # system_message = {
                    #     'role': 'system', 
                    #     'content': """
                    #         Eres un asistente de consumo energetico, y te encargas de notificar al usuario sobre los errores de consulta del usuario o del mismo sistema.
                    #         Responderas en base a la conversacion.
                    #     """
                    # }

                    prompt = f"""
                        Eres un asistente experto en análisis energético. A continuación te proporcionaré datos de la prediccion del consumo de la siguiente semana calculado en base al historico de consumo energetico correspondiente al edificio '{params[0]}'. Tu tarea es:
                
                        1. Analizar el consumo energético total a futuro predicho.
                        2. Detectar futuras anomalías o picos elevados de consumo.
                        3. Sugerir recomendaciones prácticas para optimizar el consumo energético, basándote en los patrones observados. Hazlo lo mas resumido posible.
                    """
                    system_message = {
                        "role": "system",
                        "content": prompt,
                    }
                    datosConsumoStr = "\n".join([f"{dc['fecha']} | {dc['consumo_predicho']}" for dc in datos_ultima_semana_ambiente])
                    user_message = {
                        'role': 'user',
                        "content": f"""
                            Los datos de consumo a futuro a analizar son los siguientes (formato: fecha, consumo_predicho_kwh):
                
                            Fecha | Consumo Predicho\n
                            {datosConsumoStr}
                    
                            No menciones las tareas, solo tus respuestas
                        """,
                    }
                    
                    # prompt_user = f"""
                    #     Mencionale al usuario que calculaste la prediccion y que se la mostraras a continuacion.
                    # """
                    # user_message = {
                    #     "role": "user",
                    #     "content": prompt_user,
                    # }
                    response = self.llm.invoke([system_message, user_message])
                    
                    res_human = HumanMessage(content=user_message['content'])
                    # response.id = state["messages"][-1].id
                    next_msg.append(res_human)
                    next_msg.append(response)
            else:
                system_message = {
                    'role': 'system', 
                    'content': """
                        Eres un asistente de consumo energetico, y te encargas de notificar al usuario sobre los errores de consulta del usuario o del mismo sistema.
                        Responderas en base a la conversacion.
                    """
                }
                user_message = {"role": "user", "content": "Mencionale al usuario que ocurrio un error del servidor ya que no se tiene actualizada la base de datos con el consumo de la ultima semana y por eso no se puede realizar la prediccion."}
                response = self.llm.invoke([system_message, user_message])
                #response.id = state["messages"][-1].id

                res_human = HumanMessage(content=user_message['content'])
                #res_ai = AIMessage(content=response.content)
                
                next_msg.append(res_human)
                next_msg.append(response)
            
            # print(response)

            return {"messages": next_msg, 'datos': datos_consumo}
        
        return consulta_usuario, tools_node, get_intencion, generate, nodo_consumo, conector_consumo_prediccion, nodo_prediccion
        
    def construirObjetoConsumo(self, datos):
        consumoAmbiente = {
            'amperio': sum(d['total_amperio'] for d in datos if d['total_amperio']),
            'kilovatio': sum(d['total_kilovatio'] for d in datos if d['total_kilovatio'])
        }

        consumoEdificio = sum(d['total_kilovatio_edificio'] for d in datos if d['total_kilovatio_edificio'])

        datosConsumo = [
            {
                'amperio': d['total_amperio'] or 0.00,
                'kilovatio': d['total_kilovatio'] or 0.00,
                'fecha': d['fecha'],
                'totalKilovatioEdificio': d['total_kilovatio_edificio'] or 0.00,
            } for d in datos
        ]

        objetoConsumo = {
            'consumoAmbiente': consumoAmbiente,
            'consumoEdificio': consumoEdificio,
            'datos': datosConsumo
        }

        return objetoConsumo
    
    def getConsumoEdificios(self, edificio, piso, ambiente, fechaInicio='', fechaFin='', tipo='consumo'):

        sql = ""
        if tipo=='consumo':
            params_fechas = ""
            limite = " LIMIT 20" if not (fechaInicio and fechaFin) else ""
            if fechaInicio:
                params_fechas += f" AND DATE(fecha_creacion) >= '{fechaInicio}'"

            if fechaFin:
                params_fechas += f" AND DATE(fecha_creacion) <= '{fechaFin}'"

            if (fechaInicio and fechaFin) or (fechaInicio and not fechaFin):
                sql = f"SELECT fecha_creacion AS fecha, total_amperio, total_kilovatio, (SELECT SUM(total_kilovatio) FROM monitoreo.vmostrarconsumoenergetico AS B WHERE B.idedificacion = {edificio} AND DATE(B.fecha_creacion) = g.fecha_creacion) AS total_kilovatio_edificio FROM monitoreo.vmostrarconsumoenergetico g WHERE g.idedificacion={edificio} AND g.idpiso={piso} AND g.idambiente={ambiente}{params_fechas} ORDER BY g.fecha_creacion ASC{limite};"
            else:
                sql = f"SELECT fecha_creacion AS fecha, total_amperio, total_kilovatio, (SELECT SUM(total_kilovatio) FROM monitoreo.vmostrarconsumoenergetico AS B WHERE B.idedificacion = {edificio} AND DATE(B.fecha_creacion) = g.fecha_creacion) AS total_kilovatio_edificio FROM (SELECT * FROM monitoreo.vmostrarconsumoenergetico WHERE idedificacion={edificio} AND idpiso={piso} AND idambiente={ambiente}{params_fechas} ORDER BY fecha_creacion DESC{limite}) AS g ORDER BY fecha_creacion ASC;"
            print(sql)
            try:
                datos = self.db.consultarDatos(sql)
                if datos:
                    return {"res": 1, "data": {'ok':True, 'datos': self.construirObjetoConsumo(datos), "observacion": None}, "observacion": None}
                else:
                    return {"res": 0, "data": {'ok':True, 'datos': None, "observacion": "No existen datos en ese rango de fechas. Por favor, intente buscar con otros parametros."}, "observacion": f"Al tratar de buscar la informacion de consumo del edificio '{edificio}', piso '{piso}' y ambiente '{ambiente}', no pudiste encontrar datos en la base de datos, mencionale esto al usuario."}
            except Exception as e:
                print("Error al consultar:")
                print(e)
                return {"res": 0, "data": str(e), "observacion": "Ocurrio un error inesperado al intentar conectar a la base de datos."}
        else:
            sql = f"SELECT * FROM monitoreo.vmostrarconsumoenergetico WHERE idedificacion={edificio} AND idpiso={piso} AND idambiente={ambiente} ORDER BY fecha_creacion;"
            print(sql)
            try:
                datos = pd.read_sql(sql, self.db.engine)
                if datos.shape[0] > 0:
                    return {"res": 1, "data": {'ok':True, 'datos': datos}, "observacion": None}
                else:
                    return {"res": 0, "data": {'ok':True, 'datos': None}, "observacion": f"Al tratar de buscar la informacion de consumo del edificio '{edificio}', piso '{piso}' y ambiente '{ambiente}', no pudiste encontrar datos en la base de datos, mencionale esto al usuario."}
            except Exception as e:
                print("Error al consultar:")
                print(e)
                return {"res": 0, "data": str(e), "observacion": "Ocurrio un error inesperado al intentar conectar a la base de datos."}
        
    
    
    