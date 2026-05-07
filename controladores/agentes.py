from contextlib import ExitStack
# from psycopg2 import pool
from psycopg_pool import ConnectionPool
from modelos.agentes import AgentesModelo, State
#from controladores.embedding import EmbeddingManager
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langchain_core.runnables import RunnableConfig
from typing import Generator, List, Dict, Union
import os

class AgentesControlador:
    def __init__(self, app):
        self.modelo = AgentesModelo(app)
        self.graph_builder = StateGraph(State)
        self.db_uri = self.modelo.getURIDB()
    
    def crearHilo(self):
        idHilo = self.modelo.getIdHilo()
        return idHilo
    
    def construirGrafo(self):
        (
            consulta_usuario, 
            tools_node, 
            get_intencion, 
            generate, 
            nodo_consumo, 
            conector_consumo_prediccion, 
            nodo_prediccion
        ) = self.modelo.getNodos(END, START)

        # pool = ConnectionPool(
        #     conninfo=self.db_uri,
        #     max_size=20, 
        #     kwargs={"autocommit": True}
        # )
        # memory = PostgresSaver(pool)
        # memory.setup()

        memory = InMemorySaver()
            
        self.graph_builder.add_node("consulta_usuario", consulta_usuario)
        self.graph_builder.add_node("get_intencion", get_intencion)
        self.graph_builder.add_node("nodo_consumo", nodo_consumo)
        # self.graph_builder.add_node("conector_consumo_prediccion", conector_consumo_prediccion)
        self.graph_builder.add_node("nodo_prediccion", nodo_prediccion)
        self.graph_builder.add_node("tools", tools_node)
        self.graph_builder.add_node("generate", generate)

        self.graph_builder.add_edge(START, "consulta_usuario")
        self.graph_builder.add_edge("consulta_usuario", "get_intencion")
        self.graph_builder.add_edge("tools", "generate")
        self.graph_builder.add_edge("generate", END)
        # self.graph_builder.add_edge("conector_consumo_prediccion", "consulta_usuario")
        self.graph_builder.add_edge("nodo_consumo", END)
        self.graph_builder.add_edge("nodo_prediccion", END)
        # self.graph_builder.add_edge("consulta_usuario", END)
        
        return self.graph_builder.compile(checkpointer=memory)
    
    def mostrarGrafo(self, graph):
        return graph.get_graph().draw_mermaid_png()
    
    def stream_tokens(
        self,
        hilo: str,
        tipo: str,
        mensajes: Union[str, List[Dict[str, str]]],
        cancel_event=None
    ) -> Generator[str, None, None]:
        print("Mensajes recibidos antes de la respuesta:")
        
        config: RunnableConfig = {"configurable": {"thread_id": "abc123"}}
        
        human_response = None
        while True:
            if not human_response:
                input_message = input("Escriba un mensaje...")
                human_response = {"messages": [{"role": "user", "content": input_message}]}
            #print(human_response)
        # meta = []
            for clas, chunk in self.graph_builder.stream(
                human_response,
                stream_mode=["values", "messages"] ,
                config=config,
            ):

                if clas == 'messages':
                    #print(chunk)
                    print(chunk[0].content, end='')
                    
                if clas == 'values' and '__interrupt__' in chunk:
                    #print(f"Interrupt:{chunk}")
                    msg = chunk['__interrupt__'][-1].value
                    human = input(f"[INTERRUPT '{msg}']: ")
            
                    human_response = Command(
                        resume = human
                    )
                    break
                
                human_response = None
        
        
        # Delegar streaming de tokens al modelo
        #yield from self.modelo.stream_llm(prompt_text, cancel_event=cancel_event)
    
    